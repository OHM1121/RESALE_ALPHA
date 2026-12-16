package com.artitrade.mobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.provider.DocumentsContract;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.animation.TranslateAnimation;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.PopupMenu;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.io.InputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.text.NumberFormat;
import java.text.SimpleDateFormat;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Date;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * ARTITRADE S21+ unified native console.
 *
 * Deliberately uses no WebView. The first frame, strategy tabs, account metrics,
 * lists, research, diagnostics and settings are all Android native Views.
 * Strategy execution remains in UnifiedTradingService / EXE-derived Python core.
 */
public final class UnifiedVisualActivity extends Activity {
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newFixedThreadPool(6);
    // A refresh builds a new immutable-for-read snapshot on a worker thread.
    // Never stringify and reparse the entire imported PC ledger on the UI thread.
    private static final class HistoryRow {
        final JSONObject row;
        final String source;
        final String frame;
        final long at;
        HistoryRow(JSONObject row,String source,String frame,long at){
            this.row=row;this.source=source;this.frame=frame;this.at=at;
        }
    }
    private static final class UiSnapshot {
        final JSONObject packet;
        final Map<String,Stats> totals;
        final Map<String,Stats> frames;
        final Map<String,java.util.List<HistoryRow>> histories;
        final Map<String,RealizedTrend.Series> trends;
        final Map<String,ResearchScoreGrid> researchGrids;
        final long preloadMs;
        final int preloadRows;
        final boolean reused;
        UiSnapshot(JSONObject packet,Map<String,Stats> totals,Map<String,Stats> frames,
                   Map<String,java.util.List<HistoryRow>> histories,
                   Map<String,RealizedTrend.Series> trends,
                   Map<String,ResearchScoreGrid> researchGrids,
                   long preloadMs,int preloadRows,boolean reused){
            this.packet=packet;
            this.totals=java.util.Collections.unmodifiableMap(totals);
            this.frames=java.util.Collections.unmodifiableMap(frames);
            this.histories=java.util.Collections.unmodifiableMap(histories);
            this.trends=java.util.Collections.unmodifiableMap(trends);
            this.researchGrids=java.util.Collections.unmodifiableMap(researchGrids);
            this.preloadMs=preloadMs;
            this.preloadRows=preloadRows;
            this.reused=reused;
        }
    }
    private volatile UiSnapshot uiSnapshot=new UiSnapshot(new JSONObject(),new HashMap<>(),
        new HashMap<>(),new HashMap<>(),new HashMap<>(),new HashMap<>(),
        0L,0,false);
    // Worker-only parsed record reuse. The service publishes a fresh JSON string
    // frequently, even when all historical records are unchanged.
    private final Map<String,JSONObject> tradeEvidenceCache=new ConcurrentHashMap<>();
    private final Map<String,Long> tradeEvidenceFetchedAt=new ConcurrentHashMap<>();
    private static final long POST_SALE_REFRESH_MS=20_000L;
    // Read-only execution enrichment remains dormant until the person expands
    // that exact fill. No row-page auto fetches from research SQLite.
    private final java.util.Set<String> expandedTradeEvidenceKeys=
        java.util.Collections.newSetFromMap(new ConcurrentHashMap<String,Boolean>());
    private final java.util.Set<String> pendingTradeEvidence=java.util.Collections.newSetFromMap(
        new ConcurrentHashMap<String,Boolean>());
    private String cachedLocalRaw;
    private String cachedLocalFileVersion="";
    private JSONObject cachedLocalParsed=new JSONObject();
    private boolean cachedLocalMeaningful;
    // One strategy having live rows must not suppress fallback for other
    // missing strategies. Poll only source-specific gaps and never replace local truth.
    private long lastHubGapPollMs=0L;
    private JSONObject cachedHubGapRecords=new JSONObject();
    private FrameLayout root;
    private LinearLayout content;
    private LinearLayout strategyBar;
    private TextView statusText;
    private TextView drawerBackgroundHealth;
    private TextView drawerFeedReadiness;
    private TextView clockText;
    private static final long BACKGROUND_HEARTBEAT_FRESH_MS=14_000L;
    private static final long PRELOAD_WATCHDOG_MS=40_000L;
    private static final long PRELOAD_BOTH_FEEDS_WARM_MIN_MS=22_000L;
    private volatile boolean refreshRunning=false;
    private volatile boolean uiDestroyed=false;
    private volatile boolean runtimeStartIssued=false;
    private volatile boolean brokerProbeIssued=false;
    // Keep the first visible frame as a real preparation screen, not an empty main UI.
    private volatile boolean preloadScreenReady=false;
    private boolean priorUiSessionKnown=false;
    private long preloadStartedAt=0L;
    private long preloadStartedWallMs=0L;
    private String preloadExitNote="";
    private ProgressBar startupProgress;
    private TextView startupStage, startupPercent, startupEta, startupChecks;
    private boolean startupNativeAuditSeen=false;
    private boolean startupNativeAuditReady=false;
    private long startupFirstWorkAtMs=0L;
    private int startupFirstWorkDone=-1;
    private int startupStockLoaded=0;
    private int startupStockTotal=0;
    private long startupStockFirstProgressAtMs=0L;
    private int startupDisplayPercent=0;
    private int startupUnitsDone=0,startupUnitsTotal=0;
    private long startupRateAtMs=0L;
    private int startupRateDone=-1;
    private int startupStockFirstProgressCount=0;
    private String startupMissingCause="";
    private String market="stock";
    private String policyTargetCode="";
    private String policyTargetStrategy="";
    private String policyTargetMarket="";
    private String strategy="ma";
    private String page="home";
    private boolean integratedMode=false;
    private volatile boolean aiAnalysisRunning=false;
    private JSONObject aiAnalysisReport=null;
    private String aiAnalysisScope="";
    private String aiAnalysisError="";
    // MA has its own current epoch; historical records appear only on demand.
    private boolean showLegacyMaArchive=false;
    private String historyFilterStock="current",historyFilterCoin="current";
    // History is never truncated; only the visible Android Views are paged.
    private String historyContext="";
    private int historyOffset=0;
    private String lastTappedSymbol="";
    private int consecutiveSymbolTaps=0;
    private long lastSymbolTapMs=0L;
    private float swipeX=Float.NaN;
    private float swipeY=Float.NaN;
    private View drawerOverlay;
    private static final long DRAWER_PROGRESS_REFRESH_MS=750L;
    private static final class DrawerProgressViews {
        final TextView percent;
        final ProgressBar bar;
        final TextView detail;
        DrawerProgressViews(TextView percent,ProgressBar bar,TextView detail){
            this.percent=percent;this.bar=bar;this.detail=detail;
        }
    }
    private DrawerProgressViews drawerPublishProgress;
    private DrawerProgressViews drawerImportProgress;
    private DrawerProgressViews drawerErrorExportProgress;
    private DrawerProgressViews drawerResearchExportProgress;
    private static final String EXPORT_PROGRESS_PREF="artitrade_export_progress_v076";
    private static final String EXPORT_READY_PREF="artitrade_export_prepared_v076";
    private static final String PY_EXPORT_PROGRESS="artitrade_py_backup_progress_v076.json";
    // Refresh only the visible progress widgets, not the whole drawer or its scroll position.
    // Import and publish progress are stored locally by the service after each completed unit.
    private final Runnable drawerProgressTicker=new Runnable(){
        @Override public void run(){
            if(drawerOverlay==null)return;
            refreshOpenDrawerProgress();
            main.postDelayed(this,DRAWER_PROGRESS_REFRESH_MS);
        }
    };
    // Per-table presentation choices only; original strategy rows remain unchanged.
    private final Map<String,ColumnQueryV036> uiTableQueries=new HashMap<>();
    private final Map<String,EditText[]> operationFields=new HashMap<>();
    // Unsaved drafts are isolated from the live strategy settings. Only Save applies them.
    private final Map<String,String> operationDraftValues=new HashMap<>();
    private boolean operationDraftLoaded=false;
    private static final int REQUEST_EXPORT_RESEARCH=7711;
    private static final int REQUEST_EXPORT_FULL_LEDGER=7712;
    private static final int REQUEST_IMPORT_LEDGER=7731;
    private static final int REQUEST_EXPORT_COMBINED_RESEARCH=7713;
    private static final int REQUEST_EXPORT_AI_EVIDENCE=7714;
    private static final int REQUEST_EXPORT_ERRORS=7715;
    private static final int REQUEST_EXPORT_SCOPED_ERRORS=7716;
    private String pendingAiExportScope;
    private String pendingAiExportReport;
    // Static across Activity recreation: never start a second export while
    // the previous screen's worker still owns a SQLite snapshot or SAF stream.
    private static final java.util.concurrent.atomic.AtomicBoolean fullExportRunning=
        new java.util.concurrent.atomic.AtomicBoolean(false);
    private static final java.util.concurrent.atomic.AtomicBoolean errorExportCancelRequested=
        new java.util.concurrent.atomic.AtomicBoolean(false);
    private static volatile Thread scopedErrorWorker;
    private static volatile OutputStream scopedErrorOutput;
    private byte[] pendingResearchExport;
    private String pendingResearchReports;
    private String pendingErrorsReports;
    private String pendingCombinedResearchScope;
    private String pendingScopedErrorScope;
    private static final long REFRESH_MS=3500L;
    // Bounded lightweight view update, never a second exchange/API subscription.
    private static final long FAST_PRICE_VIEW_MS=900L;
    private final java.util.ArrayList<LivePriceBinding> livePriceBindings=
        new java.util.ArrayList<>();
    private static final class LivePriceBinding{
        final String market,code,prefix,suffix;
        final TextView amount,status;
        LivePriceBinding(String market,String code,TextView amount,
                         TextView status,String prefix,String suffix){
            this.market=market;this.code=code;this.amount=amount;
            this.status=status;this.prefix=prefix;this.suffix=suffix;
        }
    }
    private final Runnable fastPriceViewTicker=new Runnable(){
        @Override public void run(){
            if(uiDestroyed)return;
            if(preloadScreenReady)refreshVisiblePriceViews();
            main.postDelayed(this,FAST_PRICE_VIEW_MS);
        }
    };

    private void bindFastVisiblePrice(JSONObject position,String scope,
             TextView amount,TextView status,String prefix,String suffix){
        if(position==null||amount==null||status==null)return;
        String code=position.optString("code",
            position.optString("symbol",position.optString("market",""))).trim();
        if("stock".equals(scope)){
            if(code.startsWith("A")&&code.length()==7)code=code.substring(1);
            if(code.endsWith("_NX"))code=code.substring(0,code.length()-3);
        }else if(!code.startsWith("KRW-"))return;
        if(code.isEmpty())return;
        livePriceBindings.add(new LivePriceBinding(scope,code,amount,status,
            prefix==null?"":prefix,suffix==null?"":suffix));
    }

    /**
     * Only adjusts displayed price text. Does not change the position JSON,
     * any wallet, PnL accounting, buy/sell decision or historical price.
     */
    private void refreshVisiblePriceViews(){
        if(livePriceBindings.isEmpty())return;
        JSONObject packet;
        try{
            String raw=getSharedPreferences("artitrade_quote_plane_v089",
                MODE_PRIVATE).getString("snapshot","{}");
            packet=new JSONObject(raw);
        }catch(Exception ignored){return;}
        if(!packet.optBoolean("ready",false))return;
        long now=System.currentTimeMillis();
        for(LivePriceBinding item:livePriceBindings){
            JSONObject marketPrices=packet.optJSONObject(item.market);
            JSONObject quotes=marketPrices==null?null:marketPrices.optJSONObject("quotes");
            JSONObject quote=quotes==null?null:quotes.optJSONObject(item.code);
            if(quote==null){
                item.amount.setText(item.prefix+"가격 조회 중"+item.suffix);
                setQuoteDot(item.status,Color.rgb(120,132,150),"실시간 수신 미확인 · 이전 원장 평가가는 최신가 아님");
                continue;
            }
            double price=quote.optDouble("price",Double.NaN);
            if(Double.isNaN(price)||Double.isInfinite(price)||price<=0)continue;
            String state=quote.optString("status","LAST");
            long expires=quote.optLong("expires_ms",0L);
            boolean fresh="FRESH".equals(state)&&expires>now;
            long tradeMs=quote.optLong("exchange_ms",0L);
            String time=quote.optString("exchange_at","");
            String source="stock".equals(item.market)?"키움":"업비트";
            if(tradeMs>0){
                long age=Math.max(0L,(now-tradeMs)/1000L);
                time=age+"초 전 체결";
            }else if(time.length()>=19){
                time=time.substring(11,19)+" 체결";
            }
            String venue=quote.optString("venue","");
            boolean officialRest="stock".equals(item.market)&&
                quote.optString("source","").contains("REST");
            String label=(fresh?"실시간 "+source+" WS":
                officialRest?source+" 공식 REST 조회값(실시간 WS 아님)":
                "마지막 "+source+" 시세(실시간 아님)");
            if("stock".equals(item.market)&&!venue.isEmpty())
                label+=" · "+venue;
            item.amount.setText(item.prefix+WonFormat.price(price)+item.suffix);
            setQuoteDot(item.status,fresh?Color.rgb(62,224,181):Color.rgb(255,194,91),
                label+(time.isEmpty()?"":" · "+time)+" · 화면용 가격 · 체결판단·원장 손익은 별도");
        }
    }


    private final Runnable periodic=new Runnable(){
        @Override public void run(){
            refresh(false);
            updateClock();
            markUiVisible(true);
            backgroundWatchdogTick();
            main.postDelayed(this,REFRESH_MS);
        }
    };

    private static final String[][] RECORDS={
        {"stock","shared","ledger","stockSharedLedger"},
        {"stock","shared","errors","stockSharedErrors"},
        {"stock","at","ledger","stockAtLedger"},
        {"stock","at","research","stockAtResearch"},
        {"stock","at","errors","stockAtErrors"},
        {"stock","at","settings","stockAtSettings"},
        {"stock","cw","ledger","stockCwLedger"},
        {"stock","cw","research","stockCwResearch"},
        {"stock","cw","errors","stockCwErrors"},
        {"stock","cw","settings","stockCwSettings"},
        {"coin","shared","ledger","coinSharedLedger"},
        {"coin","shared","errors","coinSharedErrors"},
        {"coin","general","ledger","coinGeneralLedger"},
        {"coin","general","research","coinGeneralResearch"},
        {"coin","general","errors","coinGeneralErrors"},
        {"coin","general","settings","coinGeneralSettings"},
        {"coin","ma","ledger","coinMaLedger"},
        {"coin","ma","research","coinMaResearch"},
        {"coin","ma","errors","coinMaErrors"},
        {"coin","ma","settings","coinMaSettings"}
    };

    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        // Fresh-only successor to v0.9.5: abandon ALL previous PAPER ledgers
        // before restoring UI, starting the trading service or opening any
        // exchange connections. No old-paper-holding migration is permitted.
        try{
            if(FreshEpochGateV106.mandatoryFreshStartPending(this)){
                beginMandatoryPaperFreshStart();
                return;
            }
        }catch(Throwable markerError){
            renderFreshStartBlocked("새 원장 마커 손상: "+
                markerError.getClass().getSimpleName()+
                " · 주문 및 엔진 시작을 차단했습니다.");
            return;
        }
        // Corrupt navigation preferences must never create an infinite launcher
        // crash loop. Recover ONLY view state; retain all original SQLite,
        // orders, filled trades, API credentials and research history.
        try{
            ProcessHealthV087.install(this);
            restoreNavigation(state);
        }catch(Throwable bootstrapError){
            try{new RuntimeCrashStore(this).add(
                "startup_navigation_recovered",bootstrapError);}catch(Throwable ignored){}
            market="stock";
            strategy="at";
            page="home";
            integratedMode=false;
            historyFilterStock="current";
            historyFilterCoin="current";
        }
        // v088 error logs remain private and exportable; no error-table screen.
        if("errors".equals(page))page="home";
        try{
            getWindow().setStatusBarColor(PremiumUi.BG);
            getWindow().setNavigationBarColor(PremiumUi.BG);
            root=new FrameLayout(this);
            root.setBackgroundColor(PremiumUi.BG);
            setContentView(root);
            // Rotation while warming must preserve the SAME cold-start
            // progress and deadline, not reinterpret a recreated Activity as
            // evidence of a ready broker / UI snapshot.
            preloadStartedAt=state!=null?
                state.getLong("v089_preload_elapsed_at",
                    android.os.SystemClock.elapsedRealtime()):
                android.os.SystemClock.elapsedRealtime();
            preloadStartedWallMs=state!=null?
                state.getLong("v089_preload_wall_at",
                    System.currentTimeMillis()):System.currentTimeMillis();
            recordUiEntry(state);
            if(shouldRestoreShellImmediately(state)){
                // Re-creating the Activity is NOT evidence that the trading engine
                // stopped. Draw an honest, initially stale shell immediately.
                preloadScreenReady=true;
                showShell();
            }else{
                showBoot();
                if(state!=null&&!state.getBoolean("v089_preload_ready",true)){
                    startupStockTotal=Math.max(0,state.getInt("v017_stock_loading_total",0));
                    startupStockLoaded=Math.min(startupStockTotal,Math.max(0,
                        state.getInt("v017_stock_loading_done",0)));
                    startupStockFirstProgressAtMs=android.os.SystemClock.elapsedRealtime();
                    startupStockFirstProgressCount=startupStockLoaded;
                    startupDisplayPercent=Math.max(0,state.getInt("v089_preload_pct",0));
                    renderMeasuredStartupProgress(state.getInt("v0200_units_done",0),
                        state.getInt("v0200_units_total",0),
                        state.getString("v089_preload_stage",""));
                }
                // Even if the local-hub request stalls, never trap the user in
                // the full-screen boot view waiting for an I/O worker.
                long elapsed=Math.max(0L,
                    android.os.SystemClock.elapsedRealtime()-preloadStartedAt);
                main.postDelayed(this::preloadWatchdog,
                    Math.max(200L,PRELOAD_WATCHDOG_MS-elapsed));
            }
            // Begin both original broker feeds before slow UI/hub aggregation.
            // START is idempotent and never re-arms live broker orders.
            startRuntimeLater();
            if(!preloadScreenReady)main.postDelayed(this::startupReadinessTick,500);
            main.postDelayed(()->{
                try{
                    updateStartupProgress(12,"주식·코인 백그라운드 연결 및 원장 준비");
                    refresh(true);
                }catch(Throwable e){
                    new RuntimeCrashStore(this).add("native_preload",e);
                    showFatal(e);
                }
            },120);
        }catch(Throwable e){
            try{new RuntimeCrashStore(this).add("native_onCreate",e);}catch(Throwable ignored){}
            showFatal(e);
        }
    }

    private void recordUiEntry(Bundle saved){
        android.content.SharedPreferences p=getSharedPreferences(
            "artitrade_ui_navigation_v1",MODE_PRIVATE);
        int oldPid=p.getInt("last_ui_pid",0),nowPid=android.os.Process.myPid();
        priorUiSessionKnown=oldPid>0;
        String reason=saved!=null?"ACTIVITY_RECREATED":
            oldPid>0&&oldPid!=nowPid?"PROCESS_RESTARTED":"NEW_ACTIVITY";
        p.edit().putInt("last_ui_pid",nowPid)
            .putString("last_ui_entry_kind",reason)
            .putLong("last_ui_entry_ms",System.currentTimeMillis()).apply();
    }

    private boolean isRecentBackgroundHeartbeat(){
        android.content.SharedPreferences p=getSharedPreferences(
            "artitrade_background_health_v1",MODE_PRIVATE);
        long last=p.getLong("last_heartbeat_ms",0L);
        long age=System.currentTimeMillis()-last;
        return last>0L&&age>=0L&&age<=BACKGROUND_HEARTBEAT_FRESH_MS&&
            p.getBoolean("service_running",false);
    }

    private boolean shouldRestoreShellImmediately(Bundle saved){
        // Activity recreation and a verified service heartbeat are independent
        // reasons to avoid the full-screen startup cover. UI status remains
        // 'waiting' until a new strategy snapshot confirms market connectivity.
        // Prior UI PID alone does not prove a running trading service.
        // After a genuine service/process stop, show cold-start progress again.
        // Foreground service heartbeat still bypasses repeated preload when
        // returning from sleep, another app, or Activity recreation.
        if(saved!=null)
            return saved.getBoolean("v089_preload_ready",true);
        // On a new Activity entry, SHOW the source verification screen
        // even if a healthy service already exists. START remains idempotent,
        // so this does not restart brokers, discard native warmed candles,
        // or interrupt already held orders.
        return false;
    }

    private void preloadWatchdog(){
        if(!preloadScreenReady&&!isFinishing()&&root!=null){
            // Bounded escape hatch: broker outages and holidays must never
            // trap the user behind a loading cover. No quote is marked fresh.
            preloadExitNote="사전점검 부분완료 · "+(startupMissingCause.isEmpty()
                ?"확정봉·시세·호가 백그라운드 복구 중":startupMissingCause+
                    " · 백그라운드 복구 중");
            finishPreload(false);
        }
    }

    private void startupReadinessTick(){
        if(preloadScreenReady||uiDestroyed||isFinishing())return;
        try{
            final long elapsed=android.os.SystemClock.elapsedRealtime()-preloadStartedAt;
            String raw=getSharedPreferences("artitrade_runtime_snapshot",MODE_PRIVATE)
                .getString("snapshot","{}");
            JSONObject all=new JSONObject(raw);
            JSONObject ready=all.optJSONObject("startup_preload_v081");
            long recorded=ready==null?0:ready.optLong("updated_at_ms",0L);
            boolean newObservation=recorded>=preloadStartedWallMs-1200L
                &&recorded<=System.currentTimeMillis()+1500L
                &&System.currentTimeMillis()-recorded<8500L;
            JSONObject stock=ready==null?null:ready.optJSONObject("stock");
            JSONObject coin=ready==null?null:ready.optJSONObject("coin");
            boolean engine=ready!=null&&newObservation
                &&ready.optBoolean("engine_initialized",false);
            boolean stockRequired=stock!=null&&stock.optBoolean("keys_present",false)
                &&stock.optBoolean("session_required",false);
            boolean stockReady=!stockRequired||(engine&&stock.optBoolean("ws_ready",false)
                &&stock.optInt("subscriptions",0)>0);
            boolean coinReady=engine&&coin!=null
                &&coin.optBoolean("ws_ready",false)
                &&coin.optBoolean("ws_supervisor_running",false)
                &&coin.optInt("subscriptions_requested",0)>0;
            JSONObject coinGate=coin==null?null:coin.optJSONObject("preload");
            JSONObject stockGate=stock==null?null:stock.optJSONObject("preload");
            boolean coinWarm=coinGate!=null&&coinGate.optBoolean("ready",false);
            boolean stockWarm=!stockRequired||(stockGate!=null
                &&stockGate.optBoolean("ready",false));
            JSONObject history=ready==null?null:ready.optJSONObject("rsi_history");
            JSONObject coinHistory=history==null?null:history.optJSONObject("coin");
            JSONObject stockHistory=history==null?null:history.optJSONObject("stock");
            int coinLoaded=coinHistory==null?0:coinHistory.optInt("rsi20_ready",0);
            int coinTotal=coinHistory==null?0:coinHistory.optInt("candidate_frames",0);
            int stockLoaded=stockHistory==null?0:stockHistory.optInt("rsi20_ready",0);
            int stockTotal=stockHistory==null?0:stockHistory.optInt("candidate_frames",0);
            boolean uiReady=uiSnapshot.totals.size()>=6
                &&uiSnapshot.packet.optLong("local_records_at",0L)>0;
            int progress=engine?38:16;
            String stage="기존 주문원장·주식/코인 엔진 시작 중";
            if(engine){
                progress=uiReady?60:45;
                stage=uiReady?"원장/화면 준비 완료 · 실시간 시세 연결 확인 중":
                    "거래원장 무결성 및 전략별 화면 데이터 준비 중";
                if(!stockReady){
                    progress=60;
                    stage="키움 KRX/NXT 실시간 구독 승인 대기";
                }else if(!coinReady){
                    progress=stockRequired?65:59;
                    stage="업비트 단일 WebSocket 체결가 수신 대기 · 과거봉 병행";
                }else{
                    progress=coinWarm&&stockWarm?94:82;
                    stage="주식·코인 실시간 시세 연결 확인 · RSI20 확정봉 "+
                        stockLoaded+"/"+stockTotal+"(주식), "+
                        coinLoaded+"/"+coinTotal+"(코인)";
                }
            }
            JSONObject audit=ready==null?null:ready.optJSONObject("work_audit");
            boolean audited=audit!=null&&
                "ARTITRADE_VERIFIED_PRELOAD_AUDIT_V016".equals(
                    audit.optString("schema",""))&&
                audit.optInt("work_units_total",0)>0;
            int measuredDone=0,measuredTotal=0;
            StringBuilder measuredDetail=new StringBuilder();
            if(audited){
                int units=audit.optInt("work_units_done",0);
                int total=audit.optInt("work_units_total",0);
                JSONObject historyState=audit.optJSONObject("official_history");
                JSONObject sBars=historyState==null?null:historyState.optJSONObject("stock");
                JSONObject cBars=historyState==null?null:historyState.optJSONObject("coin");
                String verified="공식 확정봉 주식 "+(sBars==null?0:sBars.optInt("ready",0))+
                    "/"+(sBars==null?0:sBars.optInt("required",0))+
                    " · 코인 "+(cBars==null?0:cBars.optInt("ready",0))+
                    "/"+(cBars==null?0:cBars.optInt("required",0));
                String firstMissing=audit.optString("first_missing","");
                startupMissingCause=firstMissing;
                startupNativeAuditReady=audit.optBoolean("ready",false);
                updateVerifiedStartupProgress(audit.optInt("percent",0),
                    verified,units,total,firstMissing);
                updateOriginalStockLoadingCounter(all.optJSONObject("stock_feed"));
                measuredDone+=units;measuredTotal+=total;
                measuredDetail.append(verified);
            }else{
                startupMissingCause="원본 사전점검 결과 수신 대기";
                updateStartupProgress(progress,stage);
                updateOriginalStockLoadingCounter(all.optJSONObject("stock_feed"));
            }
            if(startupStockTotal>0){
                measuredDone+=startupStockLoaded;measuredTotal+=startupStockTotal;
                if(measuredDetail.length()>0)measuredDetail.append("\n");
                measuredDetail.append("주식 로딩 ").append(startupStockLoaded)
                    .append(" / ").append(startupStockTotal).append("종목");
            }
            if(measuredTotal>0){
                measuredTotal+=1;
                if(uiReady)measuredDone+=1;
                renderMeasuredStartupProgress(measuredDone,measuredTotal,measuredDetail.toString());
            }else if(engine){
                renderMeasuredStartupProgress(0,0,stage);
            }
            if(engine&&uiReady&&stockReady&&coinReady){
                // Preserve the original verified feed/ledger checkpoint for
                // the vendor quote patch and independent broker recovery.
                // New read-only audits are an ADDITIONAL UI completion gate,
                // never a substitute for the original one.
                if(coinWarm&&stockWarm&&audited&&startupNativeAuditReady
                        &&startupStockTotal>0
                        &&startupStockLoaded==startupStockTotal){
                    preloadExitNote="";
                    finishPreload(true);
                    return;
                }
            }
            // 0.0.15 exited after 22s while official candle/book audits
            // were still missing. Retain the source-check screen through the
            // bounded watchdog, but never stop original background recovery.
        }catch(Exception e){
            // No network call, strategy order, or database write on the UI thread.
            if(preloadStartedAt>0&&android.os.SystemClock.elapsedRealtime()-
                preloadStartedAt>PRELOAD_WATCHDOG_MS-1500L)
                preloadExitNote="연결상태 확인 불가 · 백그라운드 재연결 유지";
        }
        main.postDelayed(this::startupReadinessTick,900);
    }

    private String readableFeedReadiness(){
        // Accurate per-market readiness from the existing service snapshot.
        // REST refreshes or an old shared preference cannot claim WS LIVE.
        try{
            JSONObject all=new JSONObject(getSharedPreferences(
                "artitrade_runtime_snapshot",MODE_PRIVATE).getString("snapshot","{}"));
            JSONObject pre=all.optJSONObject("startup_preload_v081");
            if(pre==null)return "시세: 원본 서비스 연결상태 확인 중";
            long at=pre.optLong("updated_at_ms",0L);
            if(at<=0||Math.abs(System.currentTimeMillis()-at)>10_000L)
                return "시세: 최근 실시간 연결 확인 없음 · 재연결 점검 중";
            JSONObject stock=pre.optJSONObject("stock");
            JSONObject coin=pre.optJSONObject("coin");
            JSONObject history=pre.optJSONObject("rsi_history");
            JSONObject sh=history==null?null:history.optJSONObject("stock");
            JSONObject ch=history==null?null:history.optJSONObject("coin");
            String stockLine=stock==null?"주식 WS 상태 미확인":
                !stock.optBoolean("keys_present",false)?"주식 API 키 미등록":
                !stock.optBoolean("session_required",false)?"주식 장외/휴장 · WS 체결 필수 아님":
                stock.optBoolean("ws_ready",false)?"주식 WS 구독 정상 · "+
                    stock.optInt("subscriptions",0)+"종목":
                    "주식 WS 연결/구독 확인 중";
            String coinLine=coin!=null&&coin.optBoolean("ws_ready",false)?
                "코인 WS 실제 체결가 정상 · "+
                coin.optInt("subscriptions_requested",0)+"종목 구독":
                coin!=null&&coin.optBoolean("ws_session",false)?
                "코인 WS 연결됨 · 실제 체결가 수신 대기":
                "코인 WS 연결/복구 중";
            JSONObject coinGate=coin==null?null:coin.optJSONObject("preload");
            String warm=coinGate!=null&&coinGate.optBoolean("ready",false)?
                "업비트 공식 과거봉 사전점검 완료":
                "업비트 공식 과거봉·원장 점검 중";
            return stockLine+"\n"+coinLine+"\n"+warm+
                "\nRSI20 확정봉 주식 "+(sh==null?0:sh.optInt("rsi20_ready",0))+
                "/"+(sh==null?0:sh.optInt("candidate_frames",0))+
                " · 코인 "+(ch==null?0:ch.optInt("rsi20_ready",0))+
                "/"+(ch==null?0:ch.optInt("candidate_frames",0));
        }catch(Exception e){return "시세 연결상태 갱신 중 · "+e.getClass().getSimpleName();}
    }

    private String readableBackgroundHealth(){
        android.content.SharedPreferences p=getSharedPreferences(
            "artitrade_background_health_v1",MODE_PRIVATE);
        long last=p.getLong("last_heartbeat_ms",0L);
        long age=last<=0?-1L:Math.max(0L,System.currentTimeMillis()-last)/1000L;
        String freshness=isRecentBackgroundHeartbeat()?"백그라운드 엔진 동작":
            "백그라운드 엔진 확인 필요";
        String ageText=age<0?"신호 없음":age+"초 전";
        String lock=" · CPU "+(p.getBoolean("cpu_lock",false)?"유지":"해제")+
            " · Wi-Fi "+(p.getBoolean("wifi_lock",false)?"유지":"해제");
        String entry=getSharedPreferences("artitrade_ui_navigation_v1",MODE_PRIVATE)
            .getString("last_ui_entry_kind","");
        String restart="PROCESS_RESTARTED".equals(entry)?" · 앱 프로세스 재생성 감지":
            "ACTIVITY_RECREATED".equals(entry)?" · 화면 재생성 감지":"";
        return freshness+" · 마지막 동작 "+ageText+lock+restart;
    }

    private long staleHeartbeatSinceMs=0L,lastFeedRestartMs=0L;
    private static final long STALE_BEFORE_FEED_RESTART_MS=150_000L;
    private static final long FEED_RESTART_COOLDOWN_MS=600_000L;
    /**
     * 0.2.2: the engine start was retried only in onResume(). With the screen kept open a stopped
     * engine stayed stopped (heartbeat 7,000+ s old). While the screen is visible: retry the idempotent
     * START every 30 s, and if the heartbeat is still stale after 150 s ask the service to rebuild the
     * market feeds (at most once per 10 minutes). The stale period is written to the error log so the
     * next export shows when and for how long the engine was silent.
     */
    private void backgroundWatchdogTick(){
        try{
            long now=System.currentTimeMillis();
            if(isRecentBackgroundHeartbeat()){
                if(staleHeartbeatSinceMs>0L){
                    long silent=now-staleHeartbeatSinceMs;
                    staleHeartbeatSinceMs=0L;
                    if(silent>=STALE_BEFORE_FEED_RESTART_MS)
                        new RuntimeCrashStore(this).add("ui_watchdog_engine_recovered",
                            new IllegalStateException("ENGINE_HEARTBEAT_RECOVERED_AFTER_SECONDS="+silent/1000L));
                }
                return;
            }
            if(staleHeartbeatSinceMs<=0L)staleHeartbeatSinceMs=now;
            ensureBackgroundServiceOnResume();
            long stale=now-staleHeartbeatSinceMs;
            if(stale>=STALE_BEFORE_FEED_RESTART_MS&&now-lastFeedRestartMs>=FEED_RESTART_COOLDOWN_MS){
                lastFeedRestartMs=now;
                new RuntimeCrashStore(this).add("ui_watchdog_engine_heartbeat_stale",
                    new IllegalStateException("ENGINE_HEARTBEAT_STALE_SECONDS="+stale/1000L+" feed_restart_requested"));
                restartFeeds();
            }
        }catch(Throwable ignored){}
    }

    private void ensureBackgroundServiceOnResume(){
        if(isRecentBackgroundHeartbeat())return;
        long now=System.currentTimeMillis();
        android.content.SharedPreferences p=getSharedPreferences(
            "artitrade_ui_navigation_v1",MODE_PRIVATE);
        long last=p.getLong("background_health_last_retry",0L);
        if(last>0&&now-last<30_000L)return;
        p.edit().putLong("background_health_last_retry",now).apply();
        if(!runtimeStartIssued){startRuntimeLater();return;}
        // START is idempotent in UnifiedTradingService: running.compareAndSet
        // prevents a second order engine, and it does not re-arm LIVE.
        try{
            Intent i=new Intent(this,UnifiedTradingService.class);
            i.setAction(UnifiedTradingService.START);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("native_background_resume",e);
        }
    }

    private void restoreNavigation(Bundle saved){
        android.content.SharedPreferences prefs=getSharedPreferences("artitrade_ui_navigation_v1",MODE_PRIVATE);
        market=saved==null?prefs.getString("market","stock"):saved.getString("market",prefs.getString("market","stock"));
        strategy=saved==null?prefs.getString("strategy","at"):saved.getString("strategy",prefs.getString("strategy","at"));
        page=saved==null?prefs.getString("page","home"):saved.getString("page",prefs.getString("page","home"));
        integratedMode=saved==null?prefs.getBoolean("integrated_mode",false):
            saved.getBoolean("integrated_mode",prefs.getBoolean("integrated_mode",false));
        if(integratedMode&&!("home".equals(page)||"positions".equals(page)))
            page="home";
        // v2 keys deliberately reset the legacy v0.7.17 global 'all' default.
        historyFilterStock=prefs.getString("stock_filter_v2","current");
        historyFilterCoin=prefs.getString("coin_filter_v2","current");
        if(!"stock".equals(market)&&!"coin".equals(market))market="stock";
        boolean validStrategy=false;
        for(String[] item:dashboardList(market))if(item[0].equals(strategy))validStrategy=true;
        if(!validStrategy)strategy="stock".equals(market)?"ma":"swap";
        java.util.HashSet<String> validPages=new java.util.HashSet<>(
            java.util.Arrays.asList("home","positions","pending","executions",
                "research","analysis","daily","operation","scores","errors","policyHistory","market","more"));
        if("research".equals(page))page="analysis"; // removed UI tab, keep raw export and AI data
        if(!validPages.contains(page))page="home";
    }

    private void persistNavigation(){
        getSharedPreferences("artitrade_ui_navigation_v1",MODE_PRIVATE).edit()
            .putString("market",market).putString("strategy",strategy).putString("page",page)
            .putBoolean("integrated_mode",integratedMode)
            .putString("stock_filter_v2",historyFilterStock)
            .putString("coin_filter_v2",historyFilterCoin)
            .apply();
    }

    /**
     * System rotation lock is enforced by fullUser in the Manifest.
     * When auto-rotate is enabled, retain THIS Activity during 0/90/180/270
     * degree turns: never restart the broker, kill its preload worker, discard
     * a selected SAF directory or interrupt a 500MB WAL/ZIP export.
     */
    @Override public void onConfigurationChanged(android.content.res.Configuration config){
        super.onConfigurationChanged(config);
        if(uiDestroyed||root==null)return;
        try{
            if(!preloadScreenReady){
                // Do not replace the startup view, reset the clock, or spawn
                // another background preload. Re-measure only its progress bar.
                if(startupProgress!=null){
                    android.view.ViewGroup.LayoutParams lp=startupProgress.getLayoutParams();
                    if(lp!=null){
                        lp.width=dp(Math.min(320,Math.max(140,config.screenWidthDp-76)));
                        startupProgress.setLayoutParams(lp);
                    }
                }
                root.requestLayout();
                return;
            }
            // Recreating/editing the view during user input or an active
            // background export can lose a draft or its progress dialog.
            // Keep the actual View and simply let Android resize it.
            if(fullExportRunning.get()||drawerOverlay!=null||
                "operation".equals(page)||"policyHistory".equals(page)){
                root.requestLayout();
                return;
            }
            // Recompose wide/narrow presentation from the existing immutable
            // in-memory snapshot. No SQLite reload and no new feed subscription.
            showShell();
        }catch(Throwable rotationError){
            try{new RuntimeCrashStore(this).add(
                "rotation_config_resize_recovered",rotationError);}
            catch(Throwable ignored){}
            // Failure to recompose a card must not terminate the app or
            // stop the foreground engine.
            try{root.requestLayout();}catch(Throwable ignored){}
        }
    }

    @Override protected void onSaveInstanceState(Bundle state){
        // The loading cover remains loading across 90/180/270 degree rotation.
        // A previous, valid warm UI continues to restore immediately.
        state.putBoolean("v089_preload_ready",preloadScreenReady);
        state.putLong("v089_preload_elapsed_at",preloadStartedAt);
        state.putLong("v089_preload_wall_at",preloadStartedWallMs);
        if(!preloadScreenReady){
            state.putInt("v089_preload_pct",
                startupProgress==null?0:startupProgress.getProgress());
            state.putInt("v017_stock_loading_done",startupStockLoaded);
            state.putInt("v017_stock_loading_total",startupStockTotal);
            state.putInt("v0200_units_done",startupUnitsDone);
            state.putInt("v0200_units_total",startupUnitsTotal);
            state.putString("v089_preload_stage",
                startupStage==null?"":startupStage.getText().toString());
        }
        state.putString("market",market);
        state.putString("strategy",strategy);
        state.putString("page",page);
        state.putBoolean("integrated_mode",integratedMode);
        persistNavigation();
        super.onSaveInstanceState(state);
    }

    private int dp(float v){return (int)(v*getResources().getDisplayMetrics().density+.5f);}

    private TextView text(String value,int sp){
        TextView t=new TextView(this);
        t.setText(value);
        t.setTextSize(Math.max(12,sp));
        t.setTextColor(colorByStatus(value,PremiumUi.TEXT));
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG);
        t.setIncludeFontPadding(false);
        t.setLineSpacing(dp(2),1.0f);
        return t;
    }

    private void autoSingle(TextView t,int minSp,int maxSp){
        t.setSingleLine(true);
        if(Build.VERSION.SDK_INT>=26)t.setAutoSizeTextTypeUniformWithConfiguration(minSp,maxSp,1,TypedValue.COMPLEX_UNIT_SP);
    }

    private GradientDrawable bg(int color,int stroke,int radius){
        GradientDrawable d=new GradientDrawable();
        d.setColor(color);d.setCornerRadius(dp(radius));
        if(stroke!=0)d.setStroke(dp(1),stroke);
        return d;
    }

    private int accent(){return "stock".equals(market)?PremiumUi.STOCK:PremiumUi.COIN;}

    private Button button(String label,boolean active,Runnable action){
        Button b=new Button(this);
        b.setAllCaps(false);
        b.setText(label);
        b.setTextSize(13);
        b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        boolean dangerous=label.contains("강제매도")||label.equals("실거래 ON");
        b.setTextColor(active?PremiumUi.BG:dangerous?PremiumUi.LOSS:PremiumUi.TEXT);
        b.setBackground(PremiumUi.rounded(this,
            active?accent():PremiumUi.SURFACE_HIGH,
            active?accent():dangerous?PremiumUi.LOSS:PremiumUi.LINE,12));
        b.setPadding(dp(8),0,dp(8),0);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(0);b.setMinimumHeight(0);
        b.setOnClickListener(v->action.run());
        PremiumUi.tapMotion(b);
        return b;
    }

    private LinearLayout card(){
        LinearLayout c=new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(dp(10),dp(8),dp(10),dp(8));
        c.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,13));
        return c;
    }

    private TextView segmentItem(String label,boolean active,Runnable action){
        TextView t=text(label,12);
        t.setGravity(Gravity.CENTER);
        t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        t.setTextColor(active?accent():PremiumUi.MUTED);
        t.setBackground(PremiumUi.rounded(this,
            active?PremiumUi.SURFACE_HIGH:Color.TRANSPARENT,
            active?accent():Color.TRANSPARENT,11));
        t.setOnClickListener(v->action.run());
        PremiumUi.tapMotion(t);
        return t;
    }

    private TextView strategyTab(String label,boolean active,Runnable action){
        TextView t=text(label,12);
        t.setGravity(Gravity.CENTER);
        t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        t.setTextColor(active?accent():PremiumUi.MUTED);
        t.setBackground(PremiumUi.rounded(this,
            active?PremiumUi.SURFACE_HIGH:Color.TRANSPARENT,
            active?accent():Color.TRANSPARENT,11));
        t.setOnClickListener(v->action.run());
        PremiumUi.tapMotion(t);
        return t;
    }

    private View iconAction(String glyph,Runnable action){
        PremiumIconView v=new PremiumIconView(this,
            "☰".equals(glyph)?"settings":"×".equals(glyph)?"close":"refresh",
            PremiumUi.TEXT);
        v.setBackground(PremiumUi.rounded(this,PremiumUi.SURFACE,PremiumUi.LINE,12));
        v.setContentDescription("☰".equals(glyph)?"설정 열기":"×".equals(glyph)?"닫기":"새로고침");
        v.setOnClickListener(x->action.run());
        PremiumUi.tapMotion(v);
        return v;
    }

    private LinearLayout bottomNavItem(String key,String unusedGlyph,String label){
        boolean active=key.equals(page);
        int color=active?accent():PremiumUi.MUTED;
        LinearLayout box=new LinearLayout(this);
        box.setOrientation(LinearLayout.HORIZONTAL);box.setGravity(Gravity.CENTER);
        box.setPadding(dp(2),dp(3),dp(2),dp(3));
        box.setBackground(PremiumUi.rounded(this,
            active?PremiumUi.SURFACE_HIGH:Color.TRANSPARENT,
            active?accent():Color.TRANSPARENT,11));
        PremiumIconView glyph=new PremiumIconView(this,key,color);
        box.addView(glyph,new LinearLayout.LayoutParams(dp(18),dp(25)));
        TextView caption=text(label,11);caption.setGravity(Gravity.CENTER);
        caption.setSingleLine(true);
        caption.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        caption.setTextColor(active?PremiumUi.TEXT:PremiumUi.MUTED);
        LinearLayout.LayoutParams capLp=new LinearLayout.LayoutParams(-2,dp(30));
        capLp.setMargins(dp(2),0,0,0);box.addView(caption,capLp);
        box.setContentDescription(label+(active?" · 현재 화면":" · 탭하여 이동"));
        box.setOnClickListener(v->{page=key;persistNavigation();showShell();});
        PremiumUi.tapMotion(box);
        return box;
    }

    private View divider(){
        View v=new View(this);v.setBackgroundColor(Color.rgb(35,39,53));return v;
    }

    private void showBoot(){
        root.removeAllViews();
        LinearLayout p=new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);p.setGravity(Gravity.CENTER);
        p.setPadding(dp(32),dp(24),dp(32),dp(24));
        p.setBackgroundColor(PremiumUi.BG);
        TextView brand=text("ARTITRADE",28);brand.setTypeface(null,Typeface.BOLD);brand.setLetterSpacing(.12f);
        brand.setPadding(0,0,0,dp(22));p.addView(brand);
        startupProgress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        startupProgress.setIndeterminate(false);startupProgress.setMax(100);startupProgress.setProgress(0);
        startupProgress.setProgressDrawable(startupBarDrawable());
        p.addView(startupProgress,new LinearLayout.LayoutParams(dp(Math.min(320,Math.max(180,getResources().getConfiguration().screenWidthDp-76))),dp(12)));
        startupPercent=text("0% · 작업량 확인 중",18);
        startupPercent.setTextColor(Color.rgb(178,218,255));
        startupPercent.setPadding(0,dp(12),0,0);p.addView(startupPercent);
        startupStage=text("",12);
        startupStage.setTextColor(Color.rgb(135,160,188));
        startupStage.setGravity(Gravity.CENTER);
        startupStage.setPadding(0,dp(10),0,0);p.addView(startupStage);
        // The remaining time appears only once a real processing rate has been measured.
        startupEta=text("",12);
        startupEta.setTextColor(Color.rgb(215,195,140));
        startupEta.setPadding(0,dp(8),0,0);startupEta.setVisibility(View.GONE);p.addView(startupEta);
        startupChecks=null;
        root.addView(p,new FrameLayout.LayoutParams(-1,-1));
    }

    /** Rounded dark track + gradient fill for the preparation bar. */
    private android.graphics.drawable.Drawable startupBarDrawable(){
        GradientDrawable track=new GradientDrawable();
        track.setColor(Color.rgb(26,30,38));track.setCornerRadius(dp(6));
        GradientDrawable fill=new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
            new int[]{Color.rgb(74,134,235),ChartStyle.UP});
        fill.setCornerRadius(dp(6));
        android.graphics.drawable.ClipDrawable clip=new android.graphics.drawable.ClipDrawable(
            fill,Gravity.LEFT,android.graphics.drawable.ClipDrawable.HORIZONTAL);
        android.graphics.drawable.LayerDrawable layers=new android.graphics.drawable.LayerDrawable(
            new android.graphics.drawable.Drawable[]{track,clip});
        layers.setId(0,android.R.id.background);
        layers.setId(1,android.R.id.progress);
        return layers;
    }

    /**
     * ONE progress for ALL measured start-up work: official candle checks and gates, the stock loading
     * counter and the screen data. Every number is a real count reported by the original workers; the
     * percentage is done/total of those counts. A denominator that grows while more work is discovered
     * never moves the bar backwards, and 100% is only shown by the real completion gate.
     */
    private void renderMeasuredStartupProgress(int done,int total,String detail){
        if(preloadScreenReady)return;
        startupUnitsDone=Math.max(0,done);startupUnitsTotal=Math.max(0,total);
        int percent=total>0?(int)Math.min(99L,(100L*Math.min(done,total))/total):0;
        startupDisplayPercent=Math.max(startupDisplayPercent,percent);
        if(startupProgress!=null){
            if(Build.VERSION.SDK_INT>=24)startupProgress.setProgress(startupDisplayPercent,true);
            else startupProgress.setProgress(startupDisplayPercent);
        }
        if(startupPercent!=null)startupPercent.setText(total>0
            ?startupDisplayPercent+"% · "+done+" / "+total+" 작업":"0% · 작업량 확인 중");
        if(startupStage!=null)startupStage.setText(detail==null?"":detail);
        long nowMs=android.os.SystemClock.elapsedRealtime();
        if(startupRateDone<0||done<startupRateDone){startupRateDone=done;startupRateAtMs=nowMs;}
        int gain=done-startupRateDone;
        long elapsed=nowMs-startupRateAtMs;
        if(startupEta!=null){
            if(gain>=2&&elapsed>=1500L&&total>done){
                long seconds=(long)Math.ceil((total-done)*elapsed/(1000.0*gain));
                if(seconds>0&&seconds<86400){
                    startupEta.setText("남은 시간 약 "+String.format(Locale.KOREA,"%02d:%02d",seconds/60,seconds%60));
                    startupEta.setVisibility(View.VISIBLE);
                    return;
                }
            }
            startupEta.setVisibility(View.GONE);
        }
    }

    private void updateOriginalStockLoadingCounter(JSONObject feed){
        if(preloadScreenReady||feed==null)return;
        int observedTotal=feed.optInt("preload_stock_total",0);
        int observedDone=feed.optInt("preload_stock_done",-1);
        if(observedTotal<=0||observedDone<0||observedDone>observedTotal)return;
        // Restarted scan/reordered subscription batches must not erase this
        // session's already verified completed symbol count.
        if(startupStockTotal!=observedTotal){
            if(startupStockTotal>0)return; // freeze denominator per load run
            startupStockTotal=observedTotal;
            startupStockFirstProgressAtMs=android.os.SystemClock.elapsedRealtime();
            startupStockFirstProgressCount=observedDone;
        }
        // The count itself is only recorded here; the bar/percent/ETA are drawn once, from ALL measured
        // work, by renderMeasuredStartupProgress.
        startupStockLoaded=Math.max(startupStockLoaded,observedDone);
    }

    private void updateStartupProgress(int percent,String stage){
        main.post(()->{
            if(preloadScreenReady||startupNativeAuditSeen)return;
            // Before native per-symbol counts arrive, do not show guessed 16/38/
            // 60/94 percentages. The native feed owns the completion metric.
            if(startupUnitsTotal==0&&startupStage!=null)startupStage.setText(stage);
        });
    }

    private void updateVerifiedStartupProgress(int percent,String detail,int done,
                                                int total,String firstMissing){
        if(preloadScreenReady)return;
        startupNativeAuditSeen=true;
        // Dynamic check totals are deliberately NOT a load-progress denominator.
        // Network readiness changes independently of the stock loading counter.
        // Measured work is drawn by renderMeasuredStartupProgress; no explanatory footnotes here.
    }

    private void finishPreload(boolean engineReady){
        if(preloadScreenReady)return;
        preloadScreenReady=true;
        // Never advertise 100% when the last native per-stock proof is missing.
        if(startupProgress!=null && startupStockTotal>0 &&
            startupStockLoaded==startupStockTotal)
            startupProgress.setProgress(100);
        startupProgress=null;startupStage=null;startupPercent=null;
        startupEta=null;startupChecks=null;
        showShell(); // showShell already renders the prepared snapshot once.
        updateHeader();
        if(!engineReady && statusText!=null)
            statusText.setText(preloadExitNote.isEmpty()?"원장 초기화/시세 준비 중 · 백그라운드 연결 확인":preloadExitNote);
        main.postDelayed(()->refresh(false),450);
        main.postDelayed(this::autoProbeBroker,900);
    }

    private String marketVersionLabel(){
        // Show the installed version only; no market, mode, or feature suffix.
        String version="";
        try{version=getPackageManager().getPackageInfo(getPackageName(),0).versionName;}catch(Exception ignored){}
        if(version==null||version.isEmpty())return "버전 확인 중";
        return version.matches("[0-9]+\\.[0-9]+\\.[0-9]+")
            ?version:"버전 확인 중";
    }

    private void showShell(){
        root.removeAllViews();
        drawerOverlay=null;
        statusText=null;drawerBackgroundHealth=null;
        stopDrawerProgressTicker();
        LinearLayout shell=new LinearLayout(this);shell.setOrientation(LinearLayout.VERTICAL);shell.setBackgroundColor(PremiumUi.BG);
        root.addView(shell,new FrameLayout.LayoutParams(-1,-1));

        final boolean wideHeader=getResources().getConfiguration().screenWidthDp>=720;
        LinearLayout top=new LinearLayout(this);top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(9),0,dp(6),0);
        LinearLayout brandBox=new LinearLayout(this);
        brandBox.setOrientation(LinearLayout.VERTICAL);brandBox.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout brandLine=new LinearLayout(this);brandLine.setOrientation(LinearLayout.HORIZONTAL);
        brandLine.setGravity(Gravity.CENTER_VERTICAL);
        TextView brand=text("ARTITRADE",16);
        brand.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        brand.setLetterSpacing(.065f);
        brandLine.addView(brand);
        // Show installed APK version directly to the RIGHT of ARTITRADE
        // in portrait too. Full market caption is kept only on wide screens.
        String installedVersion=marketVersionLabel();
        if(!wideHeader){
            int split=installedVersion.indexOf(" · ");
            if(split>0)installedVersion=installedVersion.substring(0,split);
        }
        TextView ver=text("  "+installedVersion,wideHeader?12:11);
        ver.setTextColor(accent());
        ver.setSingleLine(true);
        ver.setEllipsize(android.text.TextUtils.TruncateAt.END);
        brandLine.addView(ver,new LinearLayout.LayoutParams(-2,dp(22)));
        brandBox.addView(brandLine,new LinearLayout.LayoutParams(-1,dp(24)));
        top.addView(brandBox,new LinearLayout.LayoutParams(0,dp(24),1));
        top.addView(buildLinkChips(),new LinearLayout.LayoutParams(-2,dp(24)));   // 0.10.3 (#226): link state in the free space of the header


        // Keep the brand/status/header readable on narrow phones.
        clockText=text("",12);
        clockText.setTextColor(PremiumUi.MUTED);
        clockText.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams clockLp=new LinearLayout.LayoutParams(
            dp(wideHeader?98:51),dp(24));
        clockLp.setMargins(dp(4),0,dp(3),0);
        top.addView(clockText,clockLp);
        top.addView(iconAction("☰",this::openSettingsDrawer),
            new LinearLayout.LayoutParams(dp(25),dp(25)));
        shell.addView(top,new LinearLayout.LayoutParams(-1,dp(26)));

        // The four main destinations occupy their own full-width row.
        LinearLayout marketSwitch=new LinearLayout(this);
        marketSwitch.setOrientation(LinearLayout.HORIZONTAL);
        marketSwitch.setPadding(dp(1),dp(1),dp(1),dp(1));
        marketSwitch.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,14));
        TextView marketTab=segmentItem("시장","market".equals(page)&&!integratedMode,()->{
            integratedMode=false;page="market";persistNavigation();showShell();
        });
        TextView integrated=segmentItem("통합",integratedMode,()->{
            integratedMode=true;page="home";persistNavigation();showShell();
        });
        TextView stock=segmentItem("주식","stock".equals(market)&&!integratedMode&&
            !"market".equals(page),()->{
            integratedMode=false;
            if(!"stock".equals(market)){market="stock";strategy="at";resetHistoryFilter();}
            page="home";persistNavigation();showShell();
        });
        TextView coin=segmentItem("코인","coin".equals(market)&&!integratedMode&&
            !"market".equals(page),()->{
            integratedMode=false;
            if(!"coin".equals(market)){market="coin";strategy="swap";resetHistoryFilter();}
            page="home";persistNavigation();showShell();
        });
        marketSwitch.addView(marketTab,new LinearLayout.LayoutParams(0,dp(22),1));
        marketSwitch.addView(integrated,new LinearLayout.LayoutParams(0,dp(22),1));
        marketSwitch.addView(stock,new LinearLayout.LayoutParams(0,dp(22),1));
        marketSwitch.addView(coin,new LinearLayout.LayoutParams(0,dp(22),1));
        shell.addView(marketSwitch,new LinearLayout.LayoutParams(-1,dp(26)));
        shell.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));

        HorizontalScrollView sh=new HorizontalScrollView(this);sh.setHorizontalScrollBarEnabled(false);sh.setFillViewport(true);
        strategyBar=new LinearLayout(this);strategyBar.setOrientation(LinearLayout.HORIZONTAL);strategyBar.setGravity(Gravity.CENTER_VERTICAL);strategyBar.setPadding(dp(8),dp(1),dp(8),dp(1));
        sh.addView(strategyBar,new HorizontalScrollView.LayoutParams(-1,-1));if(!"market".equals(page)&&!integratedMode){
            shell.addView(sh,new LinearLayout.LayoutParams(-1,dp(27)));
            buildStrategyBar();
        }

        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setBackgroundColor(PremiumUi.BG);
        content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);content.setPadding(dp(7),dp(5),dp(7),dp(8));
        scroll.addView(content,new ScrollView.LayoutParams(-1,-2));
        scroll.setOnTouchListener((v,e)->{
            if(integratedMode||"analysis".equals(page)||"operation".equals(page)||"errors".equals(page)||
               "market".equals(page)||"policyHistory".equals(page))return false;
            if(e.getAction()==MotionEvent.ACTION_DOWN){
                swipeX=e.getX();swipeY=e.getY();
            }else if(e.getAction()==MotionEvent.ACTION_CANCEL){
                swipeX=Float.NaN;swipeY=Float.NaN;
            }else if(e.getAction()==MotionEvent.ACTION_UP
                &&!Float.isNaN(swipeX)&&!Float.isNaN(swipeY)){
                float dx=e.getX()-swipeX,dy=e.getY()-swipeY;
                swipeX=Float.NaN;swipeY=Float.NaN;
                if(StrategySwipeThreshold.shouldSwitch(dx,dy,dp(112))){
                    switchStrategy(dx<0?1:-1);
                    return true;
                }
            }
            return false;
        });
        shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));

        shell.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        LinearLayout bottom=new LinearLayout(this);bottom.setOrientation(LinearLayout.HORIZONTAL);bottom.setGravity(Gravity.CENTER);bottom.setPadding(dp(6),dp(3),dp(6),dp(3));bottom.setBackgroundColor(PremiumUi.BG);
        bottom.addView(bottomNavItem("home","⌂","대시보드"),
            new LinearLayout.LayoutParams(0,dp(46),1));
        bottom.addView(bottomNavItem("positions","◆","보유종목"),
            new LinearLayout.LayoutParams(0,dp(46),1));
        if(!integratedMode){
            bottom.addView(bottomNavItem("pending","◌","매수대기"),
                new LinearLayout.LayoutParams(0,dp(46),1));
            bottom.addView(bottomNavItem("executions","↔","체결이력"),
                new LinearLayout.LayoutParams(0,dp(46),1));
            // 0.9.9 (#222): the per-market "AI분석" tab is removed (its data stays in the ledgers and exports); analysis lives in the integrated tab
        }else{
            bottom.addView(bottomNavItem("daily","▦","일별수익"),
                new LinearLayout.LayoutParams(0,dp(46),1));
            bottom.addView(bottomNavItem("analysis","◇","분석"),
                new LinearLayout.LayoutParams(0,dp(46),1));
        }
        shell.addView(bottom,new LinearLayout.LayoutParams(-1,dp(52)));

        updateClock();
        render();
        PremiumUi.reveal(content);
    }

    private String etaText(JSONObject p){
        if(p==null)return "";
        int done=p.optInt("done",0),total=p.optInt("total",0);
        long start=p.optLong("started_at",0L);
        if(done<=0||total<=done||start<=0)return total>0?done+"/"+total:"";
        long elapsed=Math.max(1,System.currentTimeMillis()-start);
        long remain=Math.max(0,(long)((elapsed/(double)done)*(total-done)));
        long sec=remain/1000;
        return done+"/"+total+" · 예상 "+(sec>=60?(sec/60)+"분 "+(sec%60)+"초":sec+"초");
    }

    private void updateDrawerProgressView(DrawerProgressViews views,JSONObject state){
        if(views==null)return;
        int pct=state==null?0:Math.max(0,Math.min(100,state.optInt("percent",0)));
        views.percent.setText(pct+"%");
        views.bar.setProgress(pct,true);
        String stage=state==null?"":state.optString("stage","");
        boolean error=state!=null&&(state.optInt("failed",0)>0||
            stage.toUpperCase(Locale.ROOT).contains("FAILED")||
            stage.toUpperCase(Locale.ROOT).contains("ERROR"));
        int done=state==null?0:state.optInt("processed",state.optInt("done",0));
        int total=state==null?0:state.optInt("total",0);
        boolean active=total>0||(!stage.isEmpty()&&
            !"IDLE".equalsIgnoreCase(stage)&&!"WAIT".equalsIgnoreCase(stage));
        if(state!=null&&state.optBoolean("export_progress_v076",false)){
            String detail=state.optString("detail","");
            views.detail.setText(stage+(detail.isEmpty()?"":" · "+detail));
            views.detail.setMaxLines(3);
        }else{
            views.detail.setText(SyncStatusV036.phase(
                state!=null&&state.optBoolean("complete",false),
                error,done,total,active));
        }
    }

    private DrawerProgressViews addProgressBlock(LinearLayout parent,String title,JSONObject state,int accent){
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(2),dp(7),dp(2),dp(8));
        LinearLayout head=new LinearLayout(this);head.setOrientation(LinearLayout.HORIZONTAL);
        TextView t=text(title,12);t.setTypeface(null,Typeface.BOLD);t.setTextColor(Color.rgb(215,222,237));head.addView(t,new LinearLayout.LayoutParams(0,dp(24),1));
        TextView pc=text("0%",12);pc.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);pc.setTypeface(null,Typeface.BOLD);pc.setTextColor(accent);head.addView(pc,new LinearLayout.LayoutParams(dp(58),dp(24)));box.addView(head);
        ProgressBar bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);bar.setIndeterminate(false);bar.setMax(100);
        if(Build.VERSION.SDK_INT>=21)bar.setProgressTintList(android.content.res.ColorStateList.valueOf(accent));
        box.addView(bar,new LinearLayout.LayoutParams(-1,dp(8)));
        TextView d=text("",10);d.setTextColor(Color.rgb(139,151,174));d.setPadding(0,dp(5),0,0);box.addView(d);
        parent.addView(box,new LinearLayout.LayoutParams(-1,-2));
        DrawerProgressViews views=new DrawerProgressViews(pc,bar,d);
        updateDrawerProgressView(views,state);
        return views;
    }

    private JSONObject effectiveImportProgress(JSONObject raw,JSONObject snapshot){
        JSONObject state=raw==null?new JSONObject():raw;
        JSONObject server=snapshot==null?null:snapshot.optJSONObject("mserver_migration");
        if(server!=null&&!server.optBoolean("ready",false)&&server.optInt("total_chunks",0)>0
                &&!state.optBoolean("complete",false)){
            try{
                state=new JSONObject(state.toString());
                int received=server.optInt("received",0),total=server.optInt("total_chunks",0);
                state.put("stage","PC→MSERVER 업로드").put("detail","승계 ZIP 수신")
                    .put("done",received).put("total",total)
                    .put("percent",total>0?received*100/total:0);
            }catch(Exception ignored){}
        }
        return state;
    }

    private JSONObject drawerLocalProgress(String prefName,boolean importStage){
        android.content.SharedPreferences p=getSharedPreferences(prefName,MODE_PRIVATE);
        JSONObject state=new JSONObject();
        try{
            state.put("stage",p.getString("stage",""));
            state.put(importStage?"detail":"current",p.getString(importStage?"detail":"current",""));
            state.put("done",importStage?p.getLong("done",0L):p.getInt("done",0));
            state.put("total",importStage?p.getLong("total",0L):p.getInt("total",0));
            state.put("percent",p.getInt("percent",0));
            state.put("complete",p.getBoolean("complete",false));
            if(!importStage)state.put("started_at",p.getLong("started_at",0L));
        }catch(Exception ignored){}
        return state;
    }

    private JSONObject drawerExportProgress(String kind){
        android.content.SharedPreferences pref=getSharedPreferences(
            EXPORT_PROGRESS_PREF,MODE_PRIVATE);
        JSONObject state=new JSONObject();
        try{state=new JSONObject(pref.getString(kind,"{}"));}catch(Exception ignored){}
        if(!state.optBoolean("active",false)||
            !"PREPARE".equals(state.optString("stage_key","")))return state;
        // Python writes a <250-byte atomic stage file after each WAL-backed
        // source snapshot and ZIP member. Safe 750ms UI ticker, no broker I/O.
        try{
            File p=new File(getCacheDir(),PY_EXPORT_PROGRESS);
            if(p.isFile()&&p.length()<2048){
                byte[] bytes=new byte[(int)p.length()];
                try(InputStream in=new FileInputStream(p)){
                    int offset=0;
                    while(offset<bytes.length){
                        int count=in.read(bytes,offset,bytes.length-offset);
                        if(count<0)return state;
                        if(count==0)continue;
                        offset+=count;
                    }
                }
                JSONObject current=new JSONObject(new String(bytes,StandardCharsets.UTF_8));
                if(current.optLong("updated_ms",0)>=state.optLong("started_ms",Long.MAX_VALUE)){
                    state.put("percent",Math.max(state.optInt("percent",0),
                        current.optInt("percent",0)));
                    state.put("stage",current.optString("stage","ZIP 준비"));
                    state.put("detail",current.optString("detail",""));
                }
            }
        }catch(Exception ignored){}
        return state;
    }

    private void refreshOpenDrawerProgress(){
        if(drawerOverlay==null)return;
        updateHeader();
        if(drawerBackgroundHealth!=null)
            drawerBackgroundHealth.setText(readableBackgroundHealth());
        if(drawerFeedReadiness!=null)
            drawerFeedReadiness.setText(readableFeedReadiness());
        JSONObject snapshot=copyCache();
        updateDrawerProgressView(drawerPublishProgress,
            drawerLocalProgress("artitrade_mserver_sync_v078",false));
        updateDrawerProgressView(drawerImportProgress,
            effectiveImportProgress(drawerLocalProgress("artitrade_pc_ledger_import_progress_v078",true),snapshot));
        updateDrawerProgressView(drawerErrorExportProgress,drawerExportProgress("errors"));
        updateDrawerProgressView(drawerResearchExportProgress,drawerExportProgress("research"));
    }

    private void stopDrawerProgressTicker(){
        main.removeCallbacks(drawerProgressTicker);
        drawerPublishProgress=null;
        drawerImportProgress=null;
        drawerErrorExportProgress=null;
        drawerResearchExportProgress=null;
        drawerFeedReadiness=null;
    }

    private void logMserverIssue(String key,String original){
        if(original==null||original.trim().isEmpty())return;
        String clean=original.trim();
        String previous=getSharedPreferences("artitrade_mserver_issues_v036",MODE_PRIVATE)
            .getString(key,"");
        if(clean.equals(previous))return;
        getSharedPreferences("artitrade_mserver_issues_v036",MODE_PRIVATE)
            .edit().putString(key,clean).apply();
        new RuntimeCrashStore(this).add("mserver_"+key,
            new IllegalStateException(clean.length()>900?clean.substring(0,900):clean));
    }

    private void advancedServerTools(){
        String[] actions={"전체 원장 백업","절전 예외 설정","실시간 엔진 재연결"};
        new AlertDialog.Builder(this).setTitle("추가 관리 도구")
            .setItems(actions,(d,w)->{
                if(w==0)requestFullLedgerBackup();
                else if(w==1){
                    try{startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));}
                    catch(Exception e){new RuntimeCrashStore(this).add("battery_settings",e);}
                }else if(w==2)restartFeeds();
            }).setNegativeButton("닫기",null).show();
    }

    private void openSettingsDrawer(){
        if(drawerOverlay!=null)return;
        FrameLayout overlay=new FrameLayout(this);overlay.setBackgroundColor(Color.argb(125,0,0,0));
        View dim=new View(this);dim.setBackgroundColor(Color.TRANSPARENT);dim.setOnClickListener(v->closeSettingsDrawer());
        overlay.addView(dim,new FrameLayout.LayoutParams(-1,-1));

        int width=Math.min(dp(380),(int)(getResources().getDisplayMetrics().widthPixels*.88f));
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setBackgroundColor(PremiumUi.BG);
        LinearLayout panel=new LinearLayout(this);panel.setOrientation(LinearLayout.VERTICAL);panel.setPadding(dp(18),dp(18),dp(18),dp(22));scroll.addView(panel,new ScrollView.LayoutParams(-1,-2));
        LinearLayout head=new LinearLayout(this);head.setOrientation(LinearLayout.HORIZONTAL);head.setGravity(Gravity.CENTER_VERTICAL);
        TextView title=text(("stock".equals(market)?"주식":"코인")+" 설정",21);title.setTypeface(null,Typeface.BOLD);head.addView(title,new LinearLayout.LayoutParams(0,dp(42),1));
        head.addView(iconAction("×",this::closeSettingsDrawer),new LinearLayout.LayoutParams(dp(38),dp(38)));panel.addView(head);

        TextView manageTitle=text("관리",10);manageTitle.setTypeface(null,Typeface.BOLD);manageTitle.setTextColor(Color.rgb(121,130,151));manageTitle.setPadding(0,dp(16),0,dp(7));panel.addView(manageTitle);
        LinearLayout manage=card();
        TextView opRow=text("운용 설정   ·   전 전략 시드 / 최대보유",12);opRow.setTypeface(null,Typeface.BOLD);opRow.setPadding(dp(4),dp(7),dp(4),dp(7));opRow.setOnClickListener(v->{page="operation";closeSettingsDrawer();main.postDelayed(this::showShell,190);});manage.addView(opRow,new LinearLayout.LayoutParams(-1,dp(44)));
        manage.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        TextView pauseRow=text("전략 운영 (중단/실행)   ·   전략·시간봉별 켜기/끄기",12);pauseRow.setTypeface(null,Typeface.BOLD);pauseRow.setPadding(dp(4),dp(7),dp(4),dp(7));
        pauseRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::openStrategyPauseDialog,230);});
        manage.addView(pauseRow,new LinearLayout.LayoutParams(-1,dp(44)));
        manage.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        // 1.8.3 (owner: the S21+ battery swells, the ledger moves to a PC emulator without a VPN): the whole-ledger backup and its import are reachable from here
        TextView backupRow=text("전체 원장 백업   ·   PC·새 기기로 옮길 때 (API 키 제외)",12);backupRow.setTypeface(null,Typeface.BOLD);backupRow.setPadding(dp(4),dp(7),dp(4),dp(7));
        backupRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::requestFullLedgerBackup,230);});
        manage.addView(backupRow,new LinearLayout.LayoutParams(-1,dp(44)));
        manage.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        TextView importRow=text("원장 가져오기   ·   새로 설치한 앱에서 백업 폴더 선택",12);importRow.setTypeface(null,Typeface.BOLD);importRow.setPadding(dp(4),dp(7),dp(4),dp(7));
        importRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::requestLedgerImport,230);});
        manage.addView(importRow,new LinearLayout.LayoutParams(-1,dp(44)));
        manage.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        TextView scoreRow=text("엔진 점수 비교   ·   미선정 후보 포함",12);scoreRow.setTypeface(null,Typeface.BOLD);scoreRow.setPadding(dp(4),dp(7),dp(4),dp(7));scoreRow.setOnClickListener(v->{page="scores";closeSettingsDrawer();main.postDelayed(this::showShell,190);});manage.addView(scoreRow,new LinearLayout.LayoutParams(-1,dp(44)));
        TextView policyRow=text("정책이력   ·   실제 체결과 매도 판단 근거",12);
        policyRow.setPadding(dp(4),dp(7),dp(4),dp(7));
        policyRow.setOnClickListener(v->{
            policyTargetCode="";policyTargetStrategy="";policyTargetMarket="";
            page="policyHistory";closeSettingsDrawer();main.postDelayed(this::showShell,190);
        });
        manage.addView(divider(),new LinearLayout.LayoutParams(-1,dp(1)));
        manage.addView(policyRow,new LinearLayout.LayoutParams(-1,dp(44)));
        panel.addView(manage);

        LinearLayout healthPanel=card();
        TextView hTitle=text("실시간 연결 · 백그라운드",13);
        hTitle.setTextColor(PremiumUi.TEXT);
        healthPanel.addView(hTitle);
        statusText=text("실시간 연결 확인 중 · 원장 갱신 확인 중",12);
        statusText.setTextColor(PremiumUi.MUTED);
        statusText.setPadding(0,dp(6),0,0);
        healthPanel.addView(statusText);
        drawerBackgroundHealth=text(readableBackgroundHealth(),12);
        drawerBackgroundHealth.setTextColor(PremiumUi.MUTED);
        drawerBackgroundHealth.setPadding(0,dp(4),0,0);
        drawerBackgroundHealth.setMaxLines(3);
        healthPanel.addView(drawerBackgroundHealth);
        drawerFeedReadiness=text(readableFeedReadiness(),12);
        drawerFeedReadiness.setTextColor(Color.rgb(152,194,219));
        drawerFeedReadiness.setMaxLines(8);
        drawerFeedReadiness.setPadding(0,dp(6),0,0);
        healthPanel.addView(drawerFeedReadiness);
        panel.addView(healthPanel);

        TextView exportTitle=text("내보내기 진행 상황",13);
        exportTitle.setTextColor(Color.rgb(174,196,231));
        exportTitle.setPadding(0,dp(15),0,dp(7));
        panel.addView(exportTitle);
        LinearLayout exports=card();
        drawerErrorExportProgress=addProgressBlock(exports,"오류이력 ZIP 추출",
            drawerExportProgress("errors"),Color.rgb(255,174,112));
        drawerResearchExportProgress=addProgressBlock(exports,"연구이력 ZIP 추출",
            drawerExportProgress("research"),Color.rgb(92,194,244));
        panel.addView(exports);
        LinearLayout errorActions=new LinearLayout(this);
        errorActions.setOrientation(LinearLayout.HORIZONTAL);
        errorActions.setPadding(0,dp(5),0,dp(9));
        for(String[] spec:new String[][]{
            {"coin","코인 오류 추출"},{"stock","주식 오류 추출"},{"all","통합 오류 추출"}}){
            final String selected=spec[0];
            Button export=button(spec[1],false,()->requestScopedErrorExport(selected));
            export.setTextSize(10);
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(42),1);
            lp.setMargins(dp(2),0,dp(2),0);
            errorActions.addView(export,lp);
        }
        panel.addView(errorActions);
        Button stopErrors=button("진행 중인 오류 추출 취소",false,this::cancelScopedErrorExport);
        stopErrors.setTextSize(11);
        panel.addView(stopErrors,new LinearLayout.LayoutParams(-1,dp(42)));

        updateHeader();

        String brokerKey="stock".equals(market)?"kiwoom":"upbit";
        String brokerName="stock".equals(market)?"키움":"업비트";
        TextView apiTitle=text(brokerName+" API 연결",13);apiTitle.setTypeface(null,Typeface.BOLD);apiTitle.setTextColor(Color.rgb(168,176,198));apiTitle.setPadding(0,dp(18),0,dp(8));panel.addView(apiTitle);
        LinearLayout api=card();TextView brokerState=text(brokerStatusText(brokerKey),12);brokerState.setTextColor(Color.rgb(205,212,229));api.addView(brokerState);
        LinearLayout ar=new LinearLayout(this);ar.setOrientation(LinearLayout.HORIZONTAL);ar.setPadding(0,dp(12),0,0);
        ar.addView(button(brokerName+" 키 설정",true,this::apiSettings),new LinearLayout.LayoutParams(0,dp(44),1));
        LinearLayout.LayoutParams prp=new LinearLayout.LayoutParams(0,dp(44),1);prp.setMargins(dp(8),0,0,0);ar.addView(button("인증 검사",false,()->runBrokerProbe(false)),prp);
        api.addView(ar);
        if("stock".equals(market)){
            TextView receipt=text(brokerSellReceiptStatusText(),11);
            receipt.setTextColor(PremiumUi.MUTED);
            receipt.setPadding(0,dp(10),0,dp(7));
            api.addView(receipt);
            Button verify=button("키움 실제 미체결 매도주문 조회 (읽기 전용)",false,
                this::requestBrokerSellReceiptsV008);
            verify.setTextSize(11);
            api.addView(verify,new LinearLayout.LayoutParams(-1,dp(44)));
        }
        panel.addView(api);

        TextView srvTitle=text("MSERVER",14);
        srvTitle.setTypeface(null,Typeface.BOLD);
        srvTitle.setTextColor(Color.rgb(161,192,231));
        srvTitle.setPadding(0,dp(15),0,dp(7));
        panel.addView(srvTitle);
        LinearLayout tools=card();
        JSONObject snapshot=copyCache();
        JSONObject hubPub=snapshot.optJSONObject("hub_publish");
        JSONObject auth=snapshot.optJSONObject("mserver_auth");
        JSONObject sync=snapshot.optJSONObject("mserver_sync");
        JSONObject migration=snapshot.optJSONObject("pc_ledger_migration");
        JSONObject importProgress=effectiveImportProgress(
            snapshot.optJSONObject("pc_import_progress"),snapshot);
        boolean authOk=auth!=null&&auth.optBoolean("ok",false);
        String authError=auth==null?"":auth.optString("error","");
        boolean pcSyncEnabled=getSharedPreferences("artitrade_pc_live_sync_v1",
            MODE_PRIVATE).getBoolean("enabled",false);
        boolean failedPublish=(hubPub!=null&&hubPub.optInt("failed",0)>0)||
            (sync!=null&&sync.optInt("failed",0)>0);
        boolean importFailed=migration!=null&&(
            migration.optString("status","").contains("FAILED")||
            "IMPORT_FAILED".equals(migration.optString("status","")));
        if(failedPublish&&hubPub!=null)
            logMserverIssue("publisher",hubPub.optString("last_error","게시 실패"));
        if(importFailed&&migration!=null)
            logMserverIssue("migration",migration.toString());
        if(!authOk&&!authError.isEmpty())
            logMserverIssue("auth",authError);

        LinearLayout stateRow=new LinearLayout(this);
        stateRow.setOrientation(LinearLayout.HORIZONTAL);
        stateRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView connection=text("연결",13);
        connection.setTextColor(PremiumUi.TEXT);
        stateRow.addView(connection,new LinearLayout.LayoutParams(0,dp(31),1));
        String connectionState=authOk?"완료":!authError.isEmpty()?"오류":"미완료";
        TextView connectValue=text(connectionState,14);
        connectValue.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        connectValue.setTextColor(authOk?Color.rgb(92,222,177):
            !authError.isEmpty()?Color.rgb(250,125,149):Color.rgb(239,197,120));
        stateRow.addView(connectValue,new LinearLayout.LayoutParams(dp(80),dp(31)));
        tools.addView(stateRow,new LinearLayout.LayoutParams(-1,dp(31)));

        LinearLayout syncStateRow=new LinearLayout(this);
        syncStateRow.setOrientation(LinearLayout.HORIZONTAL);
        syncStateRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView syncCaption=text("PC 실시간연동",13);
        syncCaption.setTextColor(PremiumUi.TEXT);
        syncStateRow.addView(syncCaption,new LinearLayout.LayoutParams(0,dp(31),1));
        TextView syncCaptionState=text(pcSyncEnabled?"진행중":"미완료",13);
        syncCaptionState.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        syncCaptionState.setTextColor(pcSyncEnabled?Color.rgb(91,221,169):PremiumUi.MUTED);
        syncStateRow.addView(syncCaptionState,new LinearLayout.LayoutParams(dp(80),dp(31)));
        tools.addView(syncStateRow,new LinearLayout.LayoutParams(-1,dp(31)));

        drawerPublishProgress=addProgressBlock(tools,"휴대전화 원장 전송",
            sync,Color.rgb(0,196,164));
        // The first-boot clean epoch unconditionally discards all prior
        // PAPER histories. Old PC ledger migration is permanently disabled.
        drawerImportProgress=null;
        TextView freshSource=text("원장 정책: 새 PAPER만 유지 · 과거 PC 승계 차단",11);
        freshSource.setTextColor(PremiumUi.MUTED);
        tools.addView(freshSource);
        // Detailed counts, source DB names, network codes, thread/preload timing
        // and per-strategy raw verification stay in the diagnostic store.
        // Never put them in the user-facing MSERVER drawer.
        LinearLayout firstActions=new LinearLayout(this);
        firstActions.setOrientation(LinearLayout.HORIZONTAL);
        Button toggle=button(pcSyncEnabled?"실시간연동 중지":"실시간연동 시작",
            pcSyncEnabled,this::togglePcLiveSync);
        toggle.setTextSize(12);
        firstActions.addView(toggle,new LinearLayout.LayoutParams(0,dp(41),1));
        Button send=button("원장 전송",false,this::requestLedgerRepublish);
        send.setTextSize(12);
        LinearLayout.LayoutParams sendLp=new LinearLayout.LayoutParams(0,dp(41),1);
        sendLp.setMargins(dp(6),0,0,0);
        firstActions.addView(send,sendLp);
        tools.addView(firstActions,new LinearLayout.LayoutParams(-1,dp(42)));

        LinearLayout secondActions=new LinearLayout(this);
        secondActions.setOrientation(LinearLayout.HORIZONTAL);
        Button pairing=button("연결 토큰",false,this::pair);
        pairing.setTextSize(12);
        secondActions.addView(pairing,new LinearLayout.LayoutParams(0,dp(41),1));

        LinearLayout.LayoutParams secondLp=new LinearLayout.LayoutParams(-1,dp(43));
        secondLp.setMargins(0,dp(5),0,0);
        tools.addView(secondActions,secondLp);
        Button advanced=button("기타 관리 도구",false,this::advancedServerTools);
        advanced.setTextSize(12);
        LinearLayout.LayoutParams advancedLp=new LinearLayout.LayoutParams(-1,dp(37));
        advancedLp.setMargins(0,dp(5),0,0);
        tools.addView(advanced,advancedLp);
        panel.addView(tools);

        FrameLayout.LayoutParams pp=new FrameLayout.LayoutParams(width,-1,Gravity.END);overlay.addView(scroll,pp);
        drawerOverlay=overlay;root.addView(overlay,new FrameLayout.LayoutParams(-1,-1));
        TranslateAnimation anim=new TranslateAnimation(width,0,0,0);anim.setDuration(220);scroll.startAnimation(anim);
        main.removeCallbacks(drawerProgressTicker);
        main.post(drawerProgressTicker);
    }

    private void closeSettingsDrawer(){
        if(drawerOverlay==null)return;
        View old=drawerOverlay;drawerOverlay=null;
        statusText=null;drawerBackgroundHealth=null;
        stopDrawerProgressTicker();
        TranslateAnimation anim=new TranslateAnimation(0,dp(380),0,0);anim.setDuration(180);
        anim.setAnimationListener(new android.view.animation.Animation.AnimationListener(){
            public void onAnimationStart(android.view.animation.Animation a){}
            public void onAnimationRepeat(android.view.animation.Animation a){}
            public void onAnimationEnd(android.view.animation.Animation a){try{root.removeView(old);}catch(Exception ignored){}}
        });
        old.startAnimation(anim);
    }

    private void requestBrokerSellReceiptsV008(){
        try{
            Intent request=new Intent(this,UnifiedTradingService.class);
            request.setAction(UnifiedTradingService.READ_BROKER_SELLS);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(request);
            else startService(request);
            new AlertDialog.Builder(this).setTitle("키움 매도주문 확인")
                .setMessage("키움 실제 계좌의 현재 미체결 매도주문만 읽기 전용으로 조회합니다.\n\n"+
                    "이 기능은 1·2차 목표매도 주문을 새로 등록하지 않으며, "+
                    "조회 결과만으로 앱의 각 매도단계에 주문번호가 연계됐다고 판단하지 않습니다.")
                .setPositiveButton("확인",null).show();
            main.postDelayed(()->refresh(false),3500);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("broker_sell_receipt_ui_v008",e);
        }
    }

    private String brokerSellReceiptStatusText(){
        JSONObject data=copyCache().optJSONObject("broker_sell_audit");
        if(data==null)return "1·2차 실제 브로커 사전매도: 앱 PAPER 전용 · 등록 확인 불가\n"+
            "키움 실제 계좌 미체결 조회 이력 없음";
        if(!data.optBoolean("ok",false)){
            return "1·2차 실제 브로커 사전매도: 등록 확인 불가\n"+
                "조회 상태: "+data.optString("error","조회 미실행");
        }
        JSONArray rows=data.optJSONArray("orders");
        int size=rows==null?0:rows.length();
        String suffix=data.optBoolean("has_more",false)?" · 연속조회 미완료":"";
        return "키움 실제 미체결 매도 "+size+"건"+suffix+
            " · 조회 "+data.optString("verified_at","")+
            "\n1·2차 매도단계와 브로커 주문번호의 직접 연계는 미확인";
    }

    private String brokerSellStatusForHolding(JSONObject row){
        JSONObject data=copyCache().optJSONObject("broker_sell_audit");
        if(data==null||!data.optBoolean("ok",false))
            return "1·2차 실브로커 지정가: 접수 미확인 · 읽기 전용 조회 필요";
        String code=row.optString("code",row.optString("market","")).replace("A","").trim();
        JSONArray open=data.optJSONArray("orders");
        int count=0;String ids="";
        if(open!=null)for(int k=0;k<open.length();k++){
            JSONObject x=open.optJSONObject(k);
            if(x!=null&&code.equals(x.optString("code",""))){
                count++;
                if(count<=2)ids+=(ids.isEmpty()?"":", ")+x.optString("broker_order_id","");
            }
        }
        if(count>0)return "키움 실제 미체결 매도 "+count+"건 (주문 "+ids+
            ") · 1·2차 단계연계 미확인";
        if(data.optBoolean("has_more",false))
            return "1·2차 실브로커 지정가: 연속조회 미완료 · 미등록 단정 불가";
        return "키움 실제 미체결 매도 0건 · 1·2차 사전등록 증빙 없음";
    }

    private String brokerStatusText(String which){
        JSONObject c=copyCache();JSONObject storage=c.optJSONObject("broker_storage");JSONObject probe=c.optJSONObject("broker_probe");
        boolean saved=storage!=null&&storage.optBoolean("kiwoom".equals(which)?"kiwoom_saved":"upbit_saved",false);
        boolean encrypted=storage!=null&&storage.optBoolean("kiwoom".equals(which)?"kiwoom_encrypted_present":"upbit_encrypted_present",false);
        boolean decrypt=storage==null||storage.optBoolean("kiwoom".equals(which)?"kiwoom_decrypt_ok":"upbit_decrypt_ok",true);
        String masked=storage==null?"":storage.optString("kiwoom".equals(which)?"kiwoom_key_masked":"upbit_access_masked","");
        JSONObject p=probe==null?null:probe.optJSONObject(which);
        String name="kiwoom".equals(which)?"키움":"업비트";
        if(encrypted&&!decrypt)return name+" · 암호화값 존재 · Keystore 복호화 실패 · 키 재등록 필요";
        if(!saved)return name+" · 키 미저장";
        if(p==null)return name+" · "+masked+" · 저장됨 · 인증검사 필요";
        if(p.optBoolean("ok",false))return name+" · "+masked+" · 인증 정상";
        String msg=p.optString("message","인증 실패");
        if(p.optBoolean("ip_hint",false))msg+=" · 허용 IP 확인";
        return name+" · "+masked+" · "+msg;
    }


    private View space(){View v=new View(this);v.setBackgroundColor(Color.TRANSPARENT);return v;}

    private void buildStrategyBar(){
        if(strategyBar==null)return;
        strategyBar.removeAllViews();
        String[][] list=dashboardList(market);
        for(String[] item:list){
            boolean active=item[0].equals(strategy);
            TextView tab=strategyTab(item[1],active,()->{if(!item[0].equals(strategy)){strategy=item[0];resetHistoryFilter();}persistNavigation();showShell();});
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(24),1);
            if(strategyBar.getChildCount()>0)lp.setMargins(dp(4),0,0,0);
            strategyBar.addView(tab,lp);
        }
    }

    private void switchStrategy(int delta){
        String[][] visible=dashboardList(market);
        String[] a=new String[visible.length];
        for(int i=0;i<visible.length;i++)a[i]=visible[i][0];
        int idx=0;for(int i=0;i<a.length;i++)if(a[i].equals(strategy))idx=i;
        int n=idx+delta;if(n<0||n>=a.length)return;strategy=a[n];resetHistoryFilter();persistNavigation();showShell();
    }

    private void refresh(boolean first){
        if(uiDestroyed||refreshRunning)return;
        refreshRunning=true;
        io.execute(()->{
            JSONObject packet=new JSONObject();JSONObject records=new JSONObject();
            boolean reusedLocalRecords=false,meaningfulLocalRecords=false;
            try{
                LocalHubClient client=new LocalHubClient(this);
                try{packet.put("status",client.status());}catch(Exception e){packet.put("status",new JSONObject().put("ok",false));}
                try{packet.put("realtime",new RealtimeState(this).all());}catch(Exception e){packet.put("realtime",new JSONObject());}
                try{packet.put("hub_pairing",client.pairingStatus());}catch(Exception e){packet.put("hub_pairing",new JSONObject());}
                try{
                    BrokerSecretStore b=new BrokerSecretStore(this);
                    packet.put("credentials",new JSONObject().put("kiwoom",b.hasKiwoom()).put("upbit",b.hasUpbit()));
                    packet.put("broker_storage",b.status());
                    String rawProbe=getSharedPreferences("broker_probe_v1",MODE_PRIVATE).getString("result","{}");
                    packet.put("broker_probe",new JSONObject(rawProbe));
                }catch(Exception e){
                    packet.put("credentials",new JSONObject());packet.put("broker_storage",new JSONObject());packet.put("broker_probe",new JSONObject());
                }
                try{
                    android.content.SharedPreferences p=getSharedPreferences("unified_live_orders",MODE_PRIVATE);
                    packet.put("live_orders",new JSONObject().put("stock",p.getBoolean("live_stock",false)).put("coin",p.getBoolean("live_coin",false)));
                }catch(Exception e){packet.put("live_orders",new JSONObject());}
                try{
                    String raw=getSharedPreferences("artitrade_broker_sells_v008",MODE_PRIVATE)
                        .getString("receipt","{}");
                    packet.put("broker_sell_audit",new JSONObject(raw));
                }catch(Exception e){packet.put("broker_sell_audit",new JSONObject());}
                try{
                    String raw=getSharedPreferences("artitrade_runtime_snapshot",MODE_PRIVATE).getString("snapshot","{}");
                    packet.put("strategy_runtime",new JSONObject(raw));
                }catch(Exception e){packet.put("strategy_runtime",new JSONObject());}
                try{packet.put("runtime_diagnostics",new RuntimeCrashStore(this).read());}catch(Exception e){packet.put("runtime_diagnostics",new JSONArray());}

                JSONObject localRecords=new JSONObject();
                try{
                    android.content.SharedPreferences lp=getSharedPreferences("artitrade_local_records_v075",MODE_PRIVATE);
                    String fileVersion=LargeRecordStoreV087.version(this);
                    if(!fileVersion.isEmpty()){
                        reusedLocalRecords=fileVersion.equals(cachedLocalFileVersion);
                        if(reusedLocalRecords){
                            localRecords=cachedLocalParsed;
                            meaningfulLocalRecords=cachedLocalMeaningful;
                        }else{
                            // Read a single private atomic file only on VERSION CHANGE.
                            // No repeated XML SharedPreferences multi-MB string copies.
                            localRecords=new JSONObject(LargeRecordStoreV087.read(this));
                            meaningfulLocalRecords=meaningfulTree(localRecords);
                            cachedLocalFileVersion=fileVersion;
                            cachedLocalRaw=null;
                            cachedLocalParsed=localRecords;
                            cachedLocalMeaningful=meaningfulLocalRecords;
                        }
                    }else{
                        String raw=lp.getString("records","{}"); // legacy first boot
                        reusedLocalRecords=cachedLocalRaw!=null
                            &&(cachedLocalRaw==raw||cachedLocalRaw.equals(raw));
                        if(reusedLocalRecords){
                            localRecords=cachedLocalParsed;
                            meaningfulLocalRecords=cachedLocalMeaningful;
                        }else if(raw.length()>6_000_000){
                            // Legacy XML from older builds could exceed the Java heap.
                            // Ignore only the stale display cache; source trading DB intact.
                            localRecords=new JSONObject();
                            meaningfulLocalRecords=false;
                            cachedLocalRaw=null;
                            cachedLocalFileVersion="";
                            cachedLocalParsed=localRecords;
                            cachedLocalMeaningful=false;
                        }else{
                            localRecords=new JSONObject(raw);
                            meaningfulLocalRecords=meaningfulTree(localRecords);
                            cachedLocalRaw=raw;
                            cachedLocalFileVersion="";
                            cachedLocalParsed=localRecords;
                            cachedLocalMeaningful=meaningfulLocalRecords;
                        }
                    }
                    packet.put("local_records",localRecords);
                    packet.put("local_records_at",lp.getLong("updated_at",0L));
                }catch(Exception e){packet.put("local_records",new JSONObject());}
                try{
                    android.content.SharedPreferences scorePrefs=getSharedPreferences(
                        "artitrade_market_score_v005",MODE_PRIVATE);
                    packet.put("market_score_plane_v005",
                        new JSONObject(scorePrefs.getString("snapshot","{}")));
                    packet.put("market_score_plane_v005_at",
                        scorePrefs.getLong("written_at_ms",0L));
                }catch(Exception ignored){
                    packet.put("market_score_plane_v005",new JSONObject());
                }
                // Fresh PAPER epoch never reads old remote PC buckets back
                // into the new UI. Only local phone execution ledgers are
                // authoritative; MServer is an outgoing sync/status source.
                packet.put("using_hub_fallback",false);
                packet.put("hub_gap_refresh_available",false);
                packet.put("hub_gap_status","FRESH_PHONE_LEDGER_ONLY");
                try{
                    android.content.SharedPreferences sp=getSharedPreferences("artitrade_mserver_sync_v078",MODE_PRIVATE);
                    packet.put("mserver_sync",new JSONObject()
                        .put("stage",sp.getString("stage","")).put("current",sp.getString("current",""))
                        .put("done",sp.getInt("done",0)).put("processed",sp.getInt("processed",0))
                        .put("successful",sp.getInt("successful",0)).put("total",sp.getInt("total",0))
                        .put("failed",sp.getInt("failed",0)).put("percent",sp.getInt("percent",0))
                        .put("started_at",sp.getLong("started_at",0L)).put("updated_at",sp.getLong("updated_at",0L))
                        .put("complete",sp.getBoolean("complete",false)));
                }catch(Exception e){packet.put("mserver_sync",new JSONObject());}
                packet.put("pc_import_progress",new JSONObject());
                packet.put("mserver_migration",new JSONObject());
                try{
                    android.content.SharedPreferences hp=getSharedPreferences("artitrade_hub_publish_v075",MODE_PRIVATE);
                    packet.put("hub_publish",new JSONObject()
                        .put("at",hp.getLong("at",0L)).put("ok",hp.getInt("ok",0))
                        .put("failed",hp.getInt("failed",0)).put("preserved",hp.getInt("preserved",0))
                        .put("legacy_preserved",hp.getBoolean("legacy_preserved",false))
                        .put("last_error",hp.getString("last_error",""))
                        .put("last_market",hp.getString("last_market",""))
                        .put("last_strategy",hp.getString("last_strategy",""))
                        .put("last_bucket",hp.getString("last_bucket",""))
                        .put("last_http_status",hp.getInt("last_http_status",200)));
                }catch(Exception e){packet.put("hub_publish",new JSONObject());}
                packet.put("pc_ledger_migration",new JSONObject());
                try{
                    android.content.SharedPreferences ap=getSharedPreferences("artitrade_mserver_auth_v077",MODE_PRIVATE);
                    packet.put("mserver_auth",new JSONObject()
                        .put("at",ap.getLong("at",0L)).put("ok",ap.getBoolean("ok",false))
                        .put("error",ap.getString("error","")).put("http_status",ap.getInt("http_status",0)));
                }catch(Exception e){packet.put("mserver_auth",new JSONObject());}
                packet.put("records",records);packet.put("loaded_at",System.currentTimeMillis());
            }catch(Exception e){try{packet.put("refresh_error",e.getClass().getSimpleName()+": "+e.getMessage());}catch(Exception ignored){}}
            if(!preloadScreenReady)updateStartupProgress(52,"전략별 원장 데이터 확인 · 집계 중");
            long preloadStart=android.os.SystemClock.elapsedRealtime();
            UiSnapshot previous=uiSnapshot;
            Map<String,Stats> preparedTotals=new HashMap<>();
            Map<String,Stats> preparedFrames=new HashMap<>();
            // Preload summaries for every strategy in the worker, before a tab can draw them.
            // No stock/coin order, SQLite write or strategy state is changed here.
            JSONObject previousHub=previous.packet.optJSONObject("records");
            boolean hubGapChanged=!(records.toString().equals(
                previousHub==null?"{}":previousHub.toString()));
            boolean quoteChanged=!liveQuoteRevision(packet).equals(
                liveQuoteRevision(previous.packet));
            boolean recordChanged=!reusedLocalRecords||hubGapChanged||previous.totals.isEmpty();
            if(reusedLocalRecords&&meaningfulLocalRecords&&!hubGapChanged
                &&!quoteChanged&&!previous.totals.isEmpty()){
                preparedTotals=previous.totals;
                preparedFrames=previous.frames;
            }else{
                for(String m:new String[]{"stock","coin"}){
                    String[] strategies="stock".equals(m)
                        ?new String[]{"at","ma","close","gmo","trend"}
                        :new String[]{"swap","panic","general","sref","ma","sma","trend"};
                    for(String stg:strategies){
                        try{
                            Stats st=calculateStats(packet,m,stg);
                            preparedTotals.put(m+"/"+stg,st);
                            if("at".equals(stg)||"ma".equals(stg)||"general".equals(stg)||"trend".equals(stg)||isShortStrategy(stg)){
                                String[] activeFrames="trend".equals(stg)
                                    ?new String[]{"30m","60m","day"}
                                    :new String[]{"5m","30m","60m","day"};
                                for(String tf:activeFrames)
                                    preparedFrames.put(m+"/"+stg+"/"+tf,
                                        calculateStatsTf(packet,m,stg,tf,st));
                            }
                        }catch(Exception e){
                            new RuntimeCrashStore(this).add("ui_ledger_preload_"+m+"_"+stg,e);
                        }
                    }
                }
            }
            if(!preloadScreenReady)updateStartupProgress(76,"주식·코인 전략별 화면 자료 사전 계산");
            boolean ledgerChanged=preparedTotals!=previous.totals;
            // A live price changed, but SELL history/AI did not. Keep those
            // potentially huge prepared tables while repainting current prices.
            Map<String,java.util.List<HistoryRow>> histories=recordChanged
                ?prepareHistories(preparedTotals):previous.histories;
            Map<String,RealizedTrend.Series> trends=recordChanged
                ?prepareTrends(preparedTotals,preparedFrames):previous.trends;
            // Research UI removed v107: do not build thousands of orphaned
            // score-grid rows. Raw SQLite and AI-analysis sources remain intact.
            Map<String,ResearchScoreGrid> researchGrids=java.util.Collections.emptyMap();
            int rows=recordChanged?countPreparedRows(preparedTotals):previous.preloadRows;
            long preloadMs=android.os.SystemClock.elapsedRealtime()-preloadStart;
            uiSnapshot=new UiSnapshot(packet,preparedTotals,preparedFrames,histories,
                trends,researchGrids,preloadMs,rows,!ledgerChanged);
            refreshRunning=false;
            // Home has live feed indicators; historical pages need not recreate
            // hundreds of views when the ledger version has not changed.
            main.post(()->{
                if(uiDestroyed)return;
                if(!preloadScreenReady){
                    // The UI ledger worker must NOT mistake a populated book
                    // snapshot for two working live exchange subscriptions.
                    // startupReadinessTick owns the actual both-feed gate.
                    boolean summaryPrepared=packet.optLong("local_records_at",0L)>0 &&
                        uiSnapshot.totals.size()>=6;
                    if(!summaryPrepared){
                        updateStartupProgress(68,"기존 주문원장 · 전략별 화면 자료 준비 중");
                        main.postDelayed(()->refresh(true),1100);
                    }
                    return;
                }
                updateHeader();
                if(!"operation".equals(page)
                    &&(ledgerChanged||"home".equals(page)||
                        "market".equals(page)))render();
            });
        });
    }

    private void updateHeader(){
        paintLinkChips();
        if(statusText==null)return;
        JSONObject c=copyCache();JSONObject rt=c.optJSONObject("strategy_runtime");
        JSONObject mr=rt==null?null:rt.optJSONObject(market);
        boolean live=isRecentBackgroundHeartbeat()&&mr!=null&&mr.optBoolean("connected",false);
        JSONObject halted=rt==null?null:rt.optJSONObject("halted");
        boolean stopped=halted!=null&&!halted.isNull(market)&&halted.optJSONObject(market)!=null;
        long recordsAt=c.optLong("local_records_at",0L);
        String sync=recordsAt>0?" · 원장 "+Math.max(0,(System.currentTimeMillis()-recordsAt)/1000)+"초":" · 원장 준비";
        JSONObject mp=c.optJSONObject("mserver_sync");
        String progress="";
        if(mp!=null&&!mp.optBoolean("complete",false)&&mp.optInt("total",0)>0)
            progress=" · 전송 "+mp.optInt("percent",0)+"%";
        statusText.setText((live?"실시간 LIVE":"실시간 대기")+sync+progress+(stopped?" · 주문정지":""));
        statusText.setTextColor(stopped?Color.rgb(255,119,133):!progress.isEmpty()?Color.rgb(255,201,94):live?Color.rgb(62,224,181):Color.rgb(255,201,94));
    }

    private void updateClock(){
        if(clockText==null)return;
        boolean wide=getResources().getConfiguration().screenWidthDp>=720;
        SimpleDateFormat f=new SimpleDateFormat(wide?"MM/dd HH:mm":"HH:mm",Locale.KOREA);
        f.setTimeZone(TimeZone.getTimeZone("Asia/Seoul"));
        clockText.setText(f.format(new Date()));
    }

    private int countPreparedRows(Map<String,Stats> totals){
        int sum=0;
        for(Stats x:totals.values())sum+=x.positions.length()+x.executions.length()+x.research.length();
        return sum;
    }

    private static Object firstValue(JSONObject row,String... fields){
        if(row==null)return null;
        for(String key:fields){
            Object v=row.opt(key);
            if(v!=null&&v!=JSONObject.NULL&&!String.valueOf(v).trim().isEmpty()
                &&!"null".equalsIgnoreCase(String.valueOf(v)))return v;
        }
        return null;
    }

    private static String timeFrameOf(JSONObject row){
        Object raw=firstValue(row,"tf","timeframe","frame","account_frame","strategy_tf");
        return HistorySelection.frame(raw==null?"":String.valueOf(raw));
    }

    private static long rowTimestamp(JSONObject row){
        Object ts=firstValue(row,"filled_at","executed_at","fill_time","trade_time",
            "exit_at","sold_at","closed_at","ts","time","at","timestamp",
            "created_at","buy_at","entry_at","entry_ts",
            "ref_ts","ref_at","reference_ts","event_date","gmo_event_date","event_day");
        return RealizedTrend.time(ts);
    }

    private Map<String,java.util.List<HistoryRow>> prepareHistories(Map<String,Stats> totals){
        Map<String,java.util.List<HistoryRow>> buckets=new HashMap<>();
        for(Map.Entry<String,Stats> source:totals.entrySet()){
            String[] parts=source.getKey().split("/");
            if(parts.length!=2)continue;
            String m=parts[0],s=parts[1];Stats st=source.getValue();
            // Dedicated research page was removed; avoid allocating copies of
            // research arrays on every ledger refresh. AI uses source JSON.
            for(String kind:new String[]{"positions","pending","executions"}){
                JSONArray data="positions".equals(kind)?st.positions:
                    "pending".equals(kind)?st.pending:
                    "executions".equals(kind)?st.executions:st.research;
                for(int i=0;i<data.length();i++){
                    JSONObject row=data.optJSONObject(i);if(row==null)continue;
                    String frame=timeFrameOf(row);
                    // Retired Trend 5m entries are hidden from current pending/fill
                    // history. Existing open holdings remain visible for recovery.
                    if("trend".equals(s)&&"5m".equals(frame)
                        &&!"positions".equals(kind))continue;
                    HistoryRow item=new HistoryRow(row,s,frame,rowTimestamp(row));
                    // Current-strategy default, all-strategy opt-in and per-frame within the current strategy.
                    buckets.computeIfAbsent(m+"/"+s+"/"+kind+"/all",k->new java.util.ArrayList<>()).add(item);
                    buckets.computeIfAbsent(m+"/all/"+kind+"/all",k->new java.util.ArrayList<>()).add(item);
                    if(!frame.isEmpty())
                        buckets.computeIfAbsent(m+"/"+s+"/"+kind+"/"+frame,
                            k->new java.util.ArrayList<>()).add(item);
                }
            }
        }
        for(java.util.List<HistoryRow> group:buckets.values())
            group.sort((a,b)->Long.compare(b.at,a.at));
        return buckets;
    }

    private Map<String,RealizedTrend.Series> prepareTrends(Map<String,Stats> totals,Map<String,Stats> frames){
        final long queryTime=System.currentTimeMillis();
        double integratedRealized=0;boolean integratedKnown=true;
        java.util.List<RealizedTrend.Event> integratedEvents=new java.util.ArrayList<>();
        // In v0.7.17 trends were indexed only by market, which merged AT+MA+GMO+CLOSE.
        Map<String,RealizedTrend.Series> ready=new HashMap<>();
        for(Map.Entry<String,Stats> source:totals.entrySet()){
            String[] parts=source.getKey().split("/");
            if(parts.length!=2)continue;
            String m=parts[0],strategyName=parts[1];
            java.util.Map<String,java.util.List<RealizedTrend.Event>> grouped=new HashMap<>();
            grouped.put("all",new java.util.ArrayList<>());
            if(StrategyDashboardScope.showFrameCharts(strategyName))
                for(String tf:("trend".equals(strategyName)
                    ?new String[]{"30m","60m","day"}
                    :new String[]{"5m","30m","60m","day"}))
                    grouped.put(tf,new java.util.ArrayList<>());
            JSONArray fills=source.getValue().executions;
            for(int i=0;i<fills.length();i++){
                JSONObject row=fills.optJSONObject(i);if(row==null)continue;
                String side=row.optString("side",row.optString("type",""))
                    .toUpperCase(Locale.ROOT);
                if(!(side.contains("SELL")||side.contains("매도")))continue;
                double pnl=num(row,"net_profit","net_realized","net_pnl","pnl","profit");
                long at=rowTimestamp(row);
                if(at<=0||!finite(pnl))continue;
                RealizedTrend.Event event=new RealizedTrend.Event(at,pnl);
                grouped.get("all").add(event);
                if(!isShortStrategy(strategyName)&&!isDiscardedStrategy(m,strategyName))integratedEvents.add(event);      // 1.2.3: the virtual shorts are not part of the integrated result; 1.5.9: nor is a strategy that is hidden from the dashboard (the headline number leaves it out too)
                String frame=timeFrameOf(row);
                if(grouped.containsKey(frame))grouped.get(frame).add(event);
            }
            // 0.9.8 (#221): every line ends at the CURRENT confirmed P&L of the same card (strategy or frame), as of this query.
            if(isShortStrategy(strategyName)||isDiscardedStrategy(m,strategyName)){/* not part of the integrated result (1.5.9: a hidden strategy such as the coin MarketTrend is left out of the line exactly as it is left out of the headline number) */}
            else if(finite(source.getValue().realized))integratedRealized+=source.getValue().realized;else integratedKnown=false;
            for(Map.Entry<String,java.util.List<RealizedTrend.Event>> e:grouped.entrySet()){
                Stats reference="all".equals(e.getKey())?source.getValue():frames.get(m+"/"+strategyName+"/"+e.getKey());
                ready.put(StrategyDashboardScope.trend(m,strategyName,e.getKey()),
                    RealizedTrend.anchored(RealizedTrend.cumulative(e.getValue(),100),
                        reference==null?Double.NaN:reference.realized,queryTime));
            }
        }
        ready.put("integrated/all",RealizedTrend.anchored(RealizedTrend.cumulative(integratedEvents,180),
            integratedKnown?integratedRealized:Double.NaN,queryTime));
        return ready;
    }

    private Map<String,ResearchScoreGrid> prepareResearchGrids(Map<String,Stats> totals){
        Map<String,ResearchScoreGrid> grids=new HashMap<>();
        for(Map.Entry<String,Stats> entry:totals.entrySet()){
            String key=entry.getKey();
            String[] parts=key.split("/");
            if(parts.length!=2)continue;
            ResearchScoreGrid own=grids.computeIfAbsent(key,k->new ResearchScoreGrid());
            ResearchScoreGrid across=grids.computeIfAbsent(
                parts[0]+"/all",k->new ResearchScoreGrid());
            JSONArray records=entry.getValue().research;
            for(int i=0;i<records.length();i++){
                JSONObject row=records.optJSONObject(i);if(row==null)continue;
                String frame=timeFrameOf(row);
                if("trend".equals(parts[1])&&"5m".equals(frame))continue;
                if(frame.isEmpty())frame=parts[1];
                double score=num(row,"score","gmo_score_at_signal","original_score","signal_score");
                boolean purchased=bool(row,"bought","actually_bought","filled");
                boolean entered=bool(row,"entry_observed","virtual_entered","shadow_entered");
                String outcome=row.optString("outcome","").toUpperCase(Locale.ROOT);
                if(!("HIT".equals(outcome)||"MISS".equals(outcome))){
                    Boolean hit=target(row);
                    outcome=hit==null?"PENDING":hit?"HIT":"MISS";
                }
                own.add(frame,score,purchased,entered,outcome);
                across.add(frame,score,purchased,entered,outcome);
            }
        }
        return grids;
    }

    private String activeHistoryFilter(){
        String chosen="stock".equals(market)?historyFilterStock:historyFilterCoin;
        // A saved v005 5m selection must never reopen a retired Trend pane.
        return "trend".equals(strategy)&&"5m".equals(chosen)?"current":chosen;
    }

    private java.util.List<HistoryRow> selectedHistory(String kind){
        String key=StrategyDashboardScope.history(market,strategy,kind,activeHistoryFilter());
        java.util.List<HistoryRow> selected=uiSnapshot.histories.get(key);
        return selected==null?java.util.Collections.emptyList():selected;
    }

    private java.util.ArrayList<HistoryRow> legacyMaRows(String kind){
        java.util.ArrayList<HistoryRow> out=new java.util.ArrayList<>();
        if(!"ma".equals(strategy))return out;
        JSONObject legacy=ledger(market,"ma").optJSONObject("legacy_history");
        JSONArray rows=legacy==null?null:legacy.optJSONArray(kind);
        if(rows==null)return out;
        String filter=activeHistoryFilter();
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.optJSONObject(i);
            if(row==null)continue;
            String frame=timeFrameOf(row);
            if(!("all".equals(filter)||"current".equals(filter)||
                    filter.equals(frame)))continue;
            out.add(new HistoryRow(row,"ma",frame,rowTimestamp(row)));
        }
        return out;
    }

    private Button legacyMaButton(){
        return button(showLegacyMaArchive?"신규 MA":"과거 MA",false,()->{
            showLegacyMaArchive=!showLegacyMaArchive;
            historyContext="";historyOffset=0;render();
        });
    }

    private void resetHistoryFilter(){
        if("stock".equals(market))historyFilterStock="current";else historyFilterCoin="current";
        showLegacyMaArchive=false;
        historyContext="";historyOffset=0;
    }

    private void showHistoryFilterMenu(Button anchor){
        PopupMenu menu=new PopupMenu(this,anchor);
        String[] filters="stock".equals(market)
            ?new String[]{"current","all","5m","30m","60m","day","gmo","close"}
            :new String[]{"current","all","5m","30m","60m","day"};
        for(String choice:filters){
            if("trend".equals(strategy)&&"5m".equals(choice))continue;
            android.view.MenuItem item=menu.getMenu().add(HistorySelection.filterLabel(choice));
            item.setCheckable(true);item.setChecked(choice.equals(activeHistoryFilter()));
            item.setOnMenuItemClickListener(selected->{
                if("stock".equals(market))historyFilterStock=choice;
                else historyFilterCoin=choice;
                historyContext="";historyOffset=0;
                persistNavigation();render();
                return true;
            });
        }
        menu.show();
    }

    private Button historyFilterButton(){
        Button selection=button("목록 ▾ "+HistorySelection.filterLabel(activeHistoryFilter()),
            false,()->{});
        selection.setOnClickListener(v->showHistoryFilterMenu(selection));
        selection.setTextSize(13);
        return selection;
    }

    private int colorByStatus(String status,int normal){
        switch(HistorySelection.semantic(status)){
            case -1:return Color.rgb(255,119,133);
            case 1:return Color.rgb(255,194,91);
            case 2:return Color.rgb(62,224,181);
            default:return normal;
        }
    }

    private JSONObject copyCache(){
        // Packet objects are built completely before publication and are read-only afterwards.
        return uiSnapshot.packet;
    }

    private boolean meaningfulTree(Object value){
        if(value==null||value==JSONObject.NULL)return false;
        if(value instanceof JSONArray){
            JSONArray a=(JSONArray)value;
            if(a.length()>0)return true;
            return false;
        }
        if(value instanceof JSONObject){
            JSONObject o=(JSONObject)value;
            for(String key:new String[]{"positions","pending","executions","items","candidate_rows","restorations"}){
                JSONArray a=o.optJSONArray(key);if(a!=null&&a.length()>0)return true;
            }
            for(String key:new String[]{"realized_pnl","unrealized_pnl","total_pnl","candidate_count","positions_count","pending_count"}){
                if(Math.abs(o.optDouble(key,0))>0.000001)return true;
            }
            java.util.Iterator<String> it=o.keys();
            while(it.hasNext()){
                String k=it.next();
                if("schema".equals(k)||"origin".equals(k)||"ok".equals(k)||"version".equals(k))continue;
                Object child=o.opt(k);
                if(child instanceof JSONObject||child instanceof JSONArray){
                    if(meaningfulTree(child))return true;
                }
            }
        }
        return false;
    }

    private boolean meaningfulRecord(JSONObject value){
        return value!=null&&meaningfulTree(value);
    }
    private JSONObject localRecord(String key){return localRecord(copyCache(),key);}
    private JSONObject localRecord(JSONObject snapshot,String key){
        JSONObject all=snapshot.optJSONObject("local_records");if(all==null)return new JSONObject();
        try{
            String market="",strategy="",bucket="";
            if(key.startsWith("stock"))market="stock";else if(key.startsWith("coin"))market="coin";else return new JSONObject();
            if(key.contains("Shared"))strategy="shared";
            else if(key.contains("At"))strategy="at";
            else if(key.contains("Cw"))strategy="cw";
            else if(key.contains("General"))strategy="general";
            else if(key.contains("Ma"))strategy="ma";
            if(key.endsWith("Ledger"))bucket="ledger";
            else if(key.endsWith("Research"))bucket="research";
            else if(key.endsWith("Errors"))bucket="errors";
            JSONObject m=all.optJSONObject(market),st=m==null?null:m.optJSONObject(strategy);
            JSONObject out=st==null?null:st.optJSONObject(bucket);
            return out==null?new JSONObject():out;
        }catch(Exception e){return new JSONObject();}
    }

    private JSONObject record(String key){return record(copyCache(),key);}
    private JSONObject record(JSONObject snapshot,String key){
        // Fresh-only native phone ledger. Remote PC/UI records are never
        // promoted to the source of current holdings, P&L or fill evidence.
        // MSERVER is a separately verified, read-only DISASTER BACKUP, not
        // a live ledger gap filler. 0 executions in an initialized wallet
        // is a legitimate zero balance, never a reason to import old rows.
        return localRecord(snapshot,key);
    }

    private JSONObject ledger(String m,String s){return ledger(copyCache(),m,s);}
    private JSONObject ledger(JSONObject snapshot,String m,String s){
        if("trend".equals(s)){
            JSONObject local=snapshot.optJSONObject("local_records");
            JSONObject tree=local==null?null:local.optJSONObject(m);
            JSONObject trend=tree==null?null:tree.optJSONObject("trend");
            JSONObject data=trend==null?null:trend.optJSONObject("ledger");
            return data==null?new JSONObject():data;
        }
        // 1.7.0: 스와핑 / 마켓패닉 also have their own hub ledger (coin.swap / coin.panic);
        // before this they fell through to the 기준봉 ledger and their pending rows never showed.
        if("coin".equals(m)&&(isShortStrategy(s)||"swap".equals(s)||"panic".equals(s))){
            JSONObject local=snapshot.optJSONObject("local_records");
            JSONObject tree=local==null?null:local.optJSONObject("coin");
            JSONObject node=tree==null?null:tree.optJSONObject(s);
            JSONObject data=node==null?null:node.optJSONObject("ledger");
            return data==null?new JSONObject():data;
        }
        if("coin".equals(m))return record(snapshot,"ma".equals(s)?"coinMaLedger":"coinGeneralLedger");
        if("close".equals(s))return record(snapshot,"stockCwLedger");
        JSONObject base=record(snapshot,"stockAtLedger");
        if("ma".equals(s)){
            JSONObject x=base.optJSONObject("ma_subledger");return x==null?new JSONObject():x;
        }
        if("gmo".equals(s)){
            JSONObject x=base.optJSONObject("gmo");return x==null?new JSONObject():x;
        }
        return base;
    }

    private JSONObject research(String m,String s){return research(copyCache(),m,s);}
    private JSONObject research(JSONObject snapshot,String m,String s){
        if("trend".equals(s)){
            JSONObject local=snapshot.optJSONObject("local_records");
            JSONObject tree=local==null?null:local.optJSONObject(m);
            JSONObject trend=tree==null?null:tree.optJSONObject("trend");
            JSONObject data=trend==null?null:trend.optJSONObject("research");
            // MT54 standalone signal evidence can be present in both fields;
            // older MT43 evidence may exist only in the shared journal.
            // Join read-only for display without ever moving or editing a
            // wallet, a fill, or another strategy's research storage.
            JSONObject shared=local==null?null:local.optJSONObject("market_trend_research");
            JSONArray legacy=shared==null?null:shared.optJSONArray(m);
            JSONArray current=data==null?null:data.optJSONArray("items");
            JSONArray merged=new JSONArray();
            java.util.HashSet<String> seen=new java.util.HashSet<>();
            for(JSONArray source:new JSONArray[]{current,legacy}){
                if(source==null)continue;
                for(int i=0;i<source.length();i++){
                    JSONObject row=source.optJSONObject(i);
                    if(row==null||!isTrendRow(row))continue;
                    String id=row.optString("id","");
                    String key=id.isEmpty()?row.toString():id;
                    if(seen.add(key))merged.put(row);
                }
            }
            JSONObject scoped=new JSONObject();
            try{
                if(data!=null)scoped=new JSONObject(data.toString());
                scoped.put("items",merged);
                scoped.put("signals",merged.length());
                scoped.put("loaded_items",merged.length());
                scoped.put("source_total",merged.length());
                scoped.put("load_status","OK");
            }catch(org.json.JSONException ignored){}
            return scoped;
        }
        if("coin".equals(m)&&("swap".equals(s)||"panic".equals(s)))return new JSONObject();   // 1.7.0: own ledger only
        if("coin".equals(m)&&isShortStrategy(s))return new JSONObject();      // the virtual short has no signal research of its own (its trades are the ledger)
        if("coin".equals(m))return record(snapshot,"ma".equals(s)?"coinMaResearch":"coinGeneralResearch");
        if("close".equals(s))return record(snapshot,"stockCwResearch");
        JSONObject at=record(snapshot,"stockAtResearch");
        if("ma".equals(s)){
            JSONObject nested=at.optJSONObject("ma");
            if(nested!=null)return nested;
            JSONObject ma=ledger(snapshot,"stock","ma");JSONArray items=ma.optJSONArray("research");
            try{return new JSONObject().put("items",items==null?new JSONArray():items);}
            catch(Exception e){return new JSONObject();}
        }
        if("gmo".equals(s)){
            JSONObject nested=at.optJSONObject("gmo");
            return nested==null?new JSONObject():nested;
        }
        return at;
    }

    private JSONObject errors(String m,String s){
        if("coin".equals(m))return record("ma".equals(s)?"coinMaErrors":"coinGeneralErrors");
        if("close".equals(s))return record("stockCwErrors");
        return record("stockAtErrors");
    }

    private String tag(JSONObject r){
        String[] k={"strategy","strategy_name","engine","tf","mode","account","bucket"};
        for(String x:k){String v=r.optString(x,"").toLowerCase(Locale.ROOT);if(!v.isEmpty())return v;}return "";
    }

    private boolean belongs(JSONObject r,String m,String s){
        if("coin".equals(m)||"close".equals(s)||"ma".equals(s))return true;
        String t=tag(r);
        if("gmo".equals(s))return t.contains("gmo")||t.contains("수급");
        return !(t.contains("ma")||t.contains("gmo")||t.contains("close")||t.contains("cw")||t.contains("종가")||t.contains("수급"));
    }

    private JSONArray array(JSONObject o,String... keys){
        for(String k:keys){JSONArray a=o.optJSONArray(k);if(a!=null)return a;}return new JSONArray();
    }

    private JSONArray rows(JSONObject o,String m,String s,String... keys){
        JSONArray src=array(o,keys);if("coin".equals(m)||"close".equals(s)||"ma".equals(s))return src;
        JSONArray out=new JSONArray();
        for(int i=0;i<src.length();i++){JSONObject r=src.optJSONObject(i);if(r!=null&&belongs(r,m,s))out.put(r);}
        return out;
    }

    /** 0.3.7 (owner 2026-11-26): inside MarketTrend the word "기준봉" is never shown; it is "전환봉". */
    private String trendWord(JSONObject row,String text){
        return text!=null&&isTrendRow(row)?text.replace("기준봉","전환봉"):text;
    }

    private boolean isTrendRow(JSONObject row){
        if(row==null)return false;
        String mode=row.optString("entry_mode","").toUpperCase(Locale.ROOT);
        String status=row.optString("status","").toUpperCase(Locale.ROOT);
        String id=row.optString("id","");
        String reason=row.optString("reason","").toUpperCase(Locale.ROOT);
        return "trend".equalsIgnoreCase(row.optString("strategy",""))||
            mode.contains("MARKET_TREND")||mode.contains("마켓트렌드")||
            status.startsWith("TREND_")||id.startsWith("MT43:")||id.startsWith("MT54:")||
            reason.startsWith("MARKET_TREND_");
    }

    private String aiScope(){
        return market+"/"+strategy;
    }

    private double num(JSONObject o,String... keys){
        for(String k:keys){
            if(o.has(k)&&!o.isNull(k)){
                Object v=o.opt(k);if(v instanceof Number)return ((Number)v).doubleValue();
                try{return Double.parseDouble(String.valueOf(v).replace(",",""));}catch(Exception ignored){}
            }
        }
        return Double.NaN;
    }

    private boolean finite(double v){return !Double.isNaN(v)&&!Double.isInfinite(v);}

    private static final class Stats{
        JSONArray positions=new JSONArray(),pending=new JSONArray(),executions=new JSONArray(),research=new JSONArray();
        double realized=Double.NaN,unrealized=Double.NaN,total=Double.NaN,win=Double.NaN,target=Double.NaN;
        double researchActualTarget=Double.NaN,researchVirtualTarget=Double.NaN;
        int candidates=0,bought=0,confirmed=0,hits=0,closed=0;
        int researchActualEvaluated=0,researchActualHit=0,researchActualMiss=0,researchActualPending=0;
        int researchVirtualEvaluated=0,researchVirtualHit=0,researchVirtualMiss=0,researchVirtualPending=0,researchVirtualEntry=0;
        int flowPending=0,flowBought=0,flowHolding=0,flowSold=0;
        boolean flowKnown=false;
        boolean sourceReady=false;
        boolean sourceError=false;
    }

    /** A fresh but EMPTY original wallet is valid and has zero P&L.
     * The UI may NOT turn a missing or unreadable source into a fake 0.
     */
    private boolean ledgerSourceReady(JSONObject ledger){
        if(ledger==null||ledger.length()==0)return false;
        JSONObject diagnostic=ledger.optJSONObject("load_diagnostic");
        if(diagnostic!=null){
            String stage=diagnostic.optString("stage","").toUpperCase(Locale.ROOT);
            if(stage.contains("MISSING")||stage.contains("NOT_READY")||
               stage.contains("ERROR")||stage.contains("FAIL"))return false;
        }
        return ledger.has("positions")||ledger.has("holdings")||
            ledger.has("executions")||ledger.has("fills")||
            ledger.has("accounts")||ledger.has("performance_by_frame")||
            ledger.has("wallets")||ledger.has("realized_pnl")||
            ledger.has("unrealized_pnl")||ledger.has("cash")||
            ledger.has("total_pnl");
    }

    /** 0.9.1 (#212): EVERY stock strategy (AT, MA, close, MarketTrend, supply-demand) values its holding on the dashboard exactly as the holdings cards do (live quote, else the display price).
     * Until now only supply-demand did; for the others the dashboard showed the engine's own wallet.holding / holding_won, which is based on a stored mark that a quiet stock never updates
     * (and the quote overlay removes the engine's paper_pnl from the rows), so a held stock showed "보유 0원" while its card showed the real profit. An unknown price makes the sum unknown
     * ("—"), never a partial sum. Frame level and strategy level use this same function. */
    private void reconcileStockHolding(Stats st,String m){
        if(!"stock".equals(m)||st.positions==null||st.positions.length()==0)return;
        double reconciled=0;
        boolean complete=true;
        for(int i=0;i<st.positions.length();i++){
            JSONObject held=st.positions.optJSONObject(i);
            if(held==null){complete=false;break;}
            double value=tradePnL(held,"positions");
            if(!finite(value)){complete=false;break;}
            reconciled+=value;
        }
        st.unrealized=complete?reconciled:Double.NaN;
        st.total=finite(st.realized)&&complete?st.realized+reconciled:Double.NaN;
    }

    private void normalizeFreshZeroPnl(Stats st){
        if(!st.sourceReady)return;
        // With no CLOSED SELL a verified new wallet's realized P&L is
        // mathematically zero. With no OPEN holdings its floating P&L
        // is zero. Do not infer prices, fills, wins, or profits otherwise.
        if(st.flowSold==0&&st.executions.length()==0&&
            !finite(st.realized))st.realized=0.0;
        if(st.positions.length()==0&&!finite(st.unrealized))
            st.unrealized=0.0;
        if(finite(st.realized)&&finite(st.unrealized))
            st.total=st.realized+st.unrealized;
    }

    private Stats stats(String m,String s){
        Stats preloaded=uiSnapshot.totals.get(m+"/"+s);
        return preloaded==null?new Stats():preloaded;
    }
    /** Apply ONLY quote evidence from the 2.5s service heartbeat, never use
     * these display prices as executable KRX 0D sell depth or a broker fill.
     * A large SQLite UI snapshot can be 6.5-17s old without delaying price.
     */
    private void overlayLiveStockQuotes(JSONObject snapshot,JSONArray positions){
        JSONObject runtime=snapshot.optJSONObject("strategy_runtime");
        JSONObject live=runtime==null?null:runtime.optJSONObject("stock_quote_live_v086");
        JSONObject quotes=live==null?null:live.optJSONObject("quotes");
        if(quotes==null||positions==null)return;
        for(int i=0;i<positions.length();i++){
            JSONObject held=positions.optJSONObject(i);
            if(held==null||!isStockPosition(held))continue;
            String code=held.optString("code",held.optString("symbol","")).trim();
            if(code.startsWith("A")&&code.length()==7)code=code.substring(1);
            JSONObject q=quotes.optJSONObject(code);
            if(q==null)continue;  // no false live price for missing instruments
            double price=num(q,"price");
            if(!finite(price)||price<=0)continue;
            try{
                held.put("stock_quote_checked_v066",true);
                held.put("stock_quote_status",q.optString("status","NOT_RECEIVED"));
                held.put("stock_quote_source",q.optString("source",""));
                held.put("stock_quote_venue",q.optString("venue",""));
                held.put("stock_quote_exchange_at",q.optString("exchange_at",""));
                held.put("stock_quote_received_at",q.optString("received_at",""));
                held.put("stock_quote_expires_ms",q.optLong("expires_ms",0L));
                held.put("stock_quote_display_price",price);
            }catch(org.json.JSONException ignored){}
        }
    }
    private String liveQuoteRevision(JSONObject packet){
        JSONObject r=packet==null?null:packet.optJSONObject("strategy_runtime");
        JSONObject q=r==null?null:r.optJSONObject("stock_quote_live_v086");
        return q==null?"":q.optString("revision","");
    }

    private Stats calculateStats(JSONObject snapshot,String m,String s){
        Stats st=new Stats();JSONObject l=ledger(snapshot,m,s);
        st.sourceReady=ledgerSourceReady(l);
        JSONObject diagnostic=l.optJSONObject("load_diagnostic");
        st.sourceError=diagnostic!=null&&
            diagnostic.optString("stage","").toUpperCase(Locale.ROOT)
                .matches(".*(ERROR|CORRUPT|FAIL).*");
        if("trend".equals(s)){
            JSONArray all=array(l,"positions"),open=new JSONArray();
            for(int i=0;i<all.length();i++){
                JSONObject x=all.optJSONObject(i);
                if(x!=null&&"TREND_OPEN".equals(x.optString("status",""))&&
                    x.optDouble("qty",0)>0)open.put(x);
            }
            st.positions=open;
            if("stock".equals(m))overlayLiveStockQuotes(snapshot,st.positions);
            JSONObject local=snapshot.optJSONObject("local_records");
            JSONObject watches=local==null?null:local.optJSONObject("market_trend_watch");
            JSONArray rawTrendPending=watches==null?new JSONArray():array(watches,m);
            st.pending=new JSONArray();
            for(int n=0;n<rawTrendPending.length();n++){
                JSONObject candidate=rawTrendPending.optJSONObject(n);
                if(candidate!=null&&!"5m".equals(timeFrameOf(candidate)))
                    st.pending.put(candidate);
            }
            st.executions=array(l,"executions");
            st.realized=num(l,"realized_pnl");
            st.unrealized=num(l,"unrealized_pnl");
            if(finite(st.realized)&&finite(st.unrealized))st.total=st.realized+st.unrealized;
            JSONObject rs=research(snapshot,m,s);
            JSONArray rawTrendResearch=array(rs,"items");
            st.research=new JSONArray();
            for(int n=0;n<rawTrendResearch.length();n++){
                JSONObject observation=rawTrendResearch.optJSONObject(n);
                if(observation!=null&&!"5m".equals(timeFrameOf(observation)))
                    st.research.put(observation);
            }
            st.candidates=st.research.length();
            int bought=0,sold=0;
            for(int i=0;i<st.executions.length();i++){
                JSONObject x=st.executions.optJSONObject(i);
                if(x==null)continue;
                String side=x.optString("side","");
                if("BUY".equalsIgnoreCase(side))bought++;
                if("SELL".equalsIgnoreCase(side))sold++;
            }
            // 0.9.8 (#221): win rate per POSITION (see positionWinRate); counts of the dashboard come from the hub's whole-ledger
            // frame block when it has one (the execution rows are a 1,500-row preview and a SELL row is not a closed position).
            st.win=DashboardCountPolicyV0980.positionWinRate(st.executions);
            st.bought=bought;st.closed=sold;
            st.flowPending=st.pending.length();st.flowHolding=st.positions.length();
            st.flowBought=bought;st.flowSold=sold;st.flowKnown=true;
            JSONObject trendPerf=l.optJSONObject("performance_by_frame");
            if(trendPerf!=null){
                int fb=0,fh=0,fs=0;boolean any=false;
                java.util.Iterator<String> tk=trendPerf.keys();
                while(tk.hasNext()){
                    String k=tk.next();if("all".equals(k))continue;
                    JSONObject q=trendPerf.optJSONObject(k);if(q==null||!q.has("bought_count"))continue;
                    any=true;
                    fb+=q.optInt("bought_count",0);fh+=q.optInt("open_count",0);fs+=q.optInt("closed_count",0);
                }
                if(any){st.flowBought=fb;st.flowHolding=fh;st.flowSold=fs;st.bought=fb;st.closed=fs;
                    double hubWin=DashboardCountPolicyV0980.frameWinRate(trendPerf);if(finite(hubWin))st.win=hubWin;}
            }
            reconcileStockHolding(st,m);                                   // 0.9.1: same valuation as the holdings cards
            normalizeFreshZeroPnl(st);
            return st;
        }
        st.positions=rows(l,m,s,"positions","holdings");
        if("stock".equals(m))overlayLiveStockQuotes(snapshot,st.positions);
        // Shadow observations are research, not broker pending orders.
        // They remain in the trend research journal and approved evidence.
        JSONArray sourcePending=rows(l,m,s,"pending","pending_orders","orders","candidates");
        JSONArray brokerPending=new JSONArray();
        for(int i=0;i<sourcePending.length();i++){
            JSONObject candidate=sourcePending.optJSONObject(i);
            if(candidate!=null&&!candidate.optBoolean("ledger_is_virtual_only",false)
                    &&!candidate.optBoolean("virtual_entered",false))
                brokerPending.put(candidate);
        }
        st.pending=brokerPending;
        st.executions=rows(l,m,s,"executions","fills","transactions","trades");

        if("stock".equals(m)&&("at".equals(s)||"gmo".equals(s))){
            JSONArray ac=array(l,"accounts");double rr=0,uu=0;boolean rk=false,uk=false;
            for(int i=0;i<ac.length();i++){JSONObject a=ac.optJSONObject(i);if(a==null||!belongs(a,m,s))continue;
                double x=num(a,"realized_pnl","realized","net_realized");if(finite(x)){rr+=x;rk=true;}
                double y=num(a,"unrealized_pnl","holding","holding_pnl");if(finite(y)){uu+=y;uk=true;}
            }
            if(rk)st.realized=rr;if(uk)st.unrealized=uu;
        }
        if(!finite(st.realized))st.realized=num(l,"realized_pnl","realized_profit","net_realized","realized");
        if(!finite(st.unrealized))st.unrealized=num(l,"unrealized_pnl","unrealized_profit","holding_pnl","holding");
        if(!finite(st.realized))st.realized=sum(st.executions,true);
        if(!finite(st.unrealized))st.unrealized=sum(st.positions,false);
        if(finite(st.realized)&&finite(st.unrealized))st.total=st.realized+st.unrealized;
        else st.total=num(l,"total_pnl","net_pnl","profit","total_profit");

        if("stock".equals(m)){                                       // 0.9.1: every stock strategy, not only supply-demand
            // EXACT same per-position valuation as the holdings cards.
            // Engine wallet.holding is based on a DIFFERENT saved mark and
            // must never be mixed with the verified UI mark in dashboards.
            // If any held price is unknown, do not advertise a partial sum
            // as a complete profit on the strategy or integrated dashboard.
            double reconciled=0;
            boolean complete=true;
            for(int i=0;i<st.positions.length();i++){
                JSONObject held=st.positions.optJSONObject(i);
                if(held==null){complete=false;break;}
                double value=tradePnL(held,"positions");
                if(!finite(value)){complete=false;break;}
                reconciled+=value;
            }
            st.unrealized=complete?reconciled:Double.NaN;
            st.total=finite(st.realized)&&complete
                ?st.realized+reconciled:Double.NaN;
        }

        int sell=0,buy=0,known=0,wins=0;
        for(int i=0;i<st.executions.length();i++){JSONObject r=st.executions.optJSONObject(i);if(r==null)continue;
            String side=r.optString("side",r.optString("type","")).toUpperCase(Locale.ROOT);
            if(side.contains("BUY")||side.contains("매수"))buy++;
            if(side.contains("SELL")||side.contains("매도")){sell++;double p=num(r,"net_profit","net_realized","net_pnl","pnl","profit");if(finite(p)){known++;if(p>0)wins++;}}
        }
        // 0.5.7 (#174): a supply-demand position is bought in up to three split rungs and each partial fill is a row; counting the rows showed
        // 13 "buys" for 2 positions. A BUY is counted once per position and a SELL once per sell order (DashboardCountPolicyV0570).
        if("stock".equals(m)&&"gmo".equals(s)){
            int[] counts=DashboardCountPolicyV0570.gmoBuySell(st.executions);
            buy=counts[0];sell=counts[1];
        }
        st.closed=sell;if(known>0)st.win=wins*100.0/known;
        double positionWin=DashboardCountPolicyV0980.positionWinRate(st.executions);if(finite(positionWin))st.win=positionWin;   // 0.9.8: per position, not per SELL row
        double remoteWin=num(l,"win_rate","win_rate_pct");if(finite(remoteWin))st.win=remoteWin;

        JSONObject actual=l.optJSONObject("actual_target");
        if(actual!=null){
            double confirmed=num(actual,"hit");
            // A conditional 1/1 among completed positions is not 100%
            // of the 10 positions which entered. Outstanding target statuses
            // are denominator entries, never assumed MISS or SUCCESS.
            int pending=actual.optInt("pending",0);
            int decided=actual.optInt("evaluated",
                actual.optInt("hit",0)+actual.optInt("miss",0));
            int eligible=actual.optInt("eligible",decided+pending);
            if(finite(confirmed)&&eligible>0)st.target=100.0*confirmed/eligible;
            else st.target=num(actual,"rate_pct");
        }
        st.flowPending=st.pending.length();st.flowHolding=st.positions.length();st.flowBought=buy;st.flowSold=sell;
        JSONObject perf=l.optJSONObject("performance_by_frame");
        if(perf!=null){
            int fp=0,fb=0,fh=0,fs=0;boolean any=false;
            java.util.Iterator<String> keys=perf.keys();
            while(keys.hasNext()){
                String k=keys.next();if("all".equals(k))continue;
                JSONObject q=perf.optJSONObject(k);if(q==null)continue;any=true;
                fp+=q.optInt("pending_count",0);
                fb+=q.has("bought_count")?q.optInt("bought_count",0):q.optInt("total_trades",0);
                fh+=q.optInt("open_count",0);fs+=q.optInt("closed_count",0);
            }
            if(any){st.flowPending=fp;st.flowBought=fb;st.flowHolding=fh;st.flowSold=fs;}
        }

        JSONObject rs=research(snapshot,m,s);JSONArray items=rs.optJSONArray("items");
        if(items==null&&"ma".equals(s))items=l.optJSONArray("research");
        if(items==null)items=new JSONArray();
        JSONArray filtered=new JSONArray();
        for(int i=0;i<items.length();i++){
            JSONObject r=items.optJSONObject(i);
            if(r!=null&&("trend".equals(s)||
                (("coin".equals(m)||"close".equals(s)||belongs(r,m,s))&&
                 !isTrendRow(r))))filtered.put(r);
        }
        st.research=filtered;
        st.candidates=rs.has("signals")?rs.optInt("signals",filtered.length()):filtered.length();
        st.bought=rs.has("bought")?rs.optInt("bought",0):0;
        JSONObject ra=rs.optJSONObject("actual_summary"),rv=rs.optJSONObject("virtual_summary");
        if(ra!=null){
            st.researchActualEvaluated=ra.optInt("evaluated",0);st.researchActualHit=ra.optInt("hit",0);
            st.researchActualMiss=ra.optInt("miss",0);st.researchActualPending=ra.optInt("pending",0);
            st.researchActualTarget=num(ra,"rate_pct");
        }
        if(rv!=null){
            st.researchVirtualEvaluated=rv.optInt("evaluated",0);st.researchVirtualHit=rv.optInt("hit",0);
            st.researchVirtualMiss=rv.optInt("miss",0);st.researchVirtualPending=rv.optInt("pending",0);
            st.researchVirtualTarget=num(rv,"rate_pct");
        }
        st.researchVirtualEntry=rs.optInt("virtual_entry",0);
        st.confirmed=st.researchActualEvaluated+st.researchVirtualEvaluated;
        st.hits=st.researchActualHit+st.researchVirtualHit;
        normalizeFreshZeroPnl(st);
        return st;
    }

    private JSONArray filterTf(JSONArray src,String tf){
        JSONArray out=new JSONArray();
        if(src==null)return out;
        for(int i=0;i<src.length();i++){
            JSONObject r=src.optJSONObject(i);if(r==null)continue;
            String x=r.optString("tf",r.optString("frame",""));
            if(tf.equals(x))out.put(r);
        }
        return out;
    }

    private Stats statsTf(String m,String stg,String tf){
        Stats preloaded=uiSnapshot.frames.get(m+"/"+stg+"/"+tf);
        return preloaded==null?new Stats():preloaded;
    }
    private Stats calculateStatsTf(JSONObject snapshot,String m,String stg,String tf,Stats all){
        Stats st=new Stats();
        st.sourceReady=all.sourceReady;
        st.sourceError=all.sourceError;
        st.positions=filterTf(all.positions,tf);st.pending=filterTf(all.pending,tf);st.executions=filterTf(all.executions,tf);st.research=filterTf(all.research,tf);
        JSONObject l=ledger(snapshot,m,stg);
        JSONObject pf=l.optJSONObject("performance_by_frame");JSONObject p=pf==null?null:pf.optJSONObject(tf);
        if(p!=null){
            st.realized=num(p,"realized_won","realized_pnl","realized");
            st.unrealized=num(p,"holding_won","unrealized_pnl","holding");
            st.target=num(p,"actual_target_rate_pct");
            st.flowPending=p.optInt("pending_count",st.pending.length());
            st.flowBought=p.has("bought_count")?p.optInt("bought_count",0):p.optInt("total_trades",0);
            st.flowHolding=p.optInt("open_count",st.positions.length());
            st.flowSold=p.optInt("closed_count",0);
            st.flowKnown=true;
        }
        if(!finite(st.realized)||!finite(st.unrealized)){
            JSONArray ac=array(l,"accounts");
            for(int i=0;i<ac.length();i++){
                JSONObject a=ac.optJSONObject(i);if(a==null||!tf.equals(a.optString("tf","")))continue;
                double rr=num(a,"realized_pnl","realized","net_realized");
                double uu=num(a,"unrealized_pnl","holding","holding_pnl");
                if(finite(rr))st.realized=rr;if(finite(uu))st.unrealized=uu;
            }
        }
        if(!finite(st.realized))st.realized=sum(st.executions,true);
        if(!finite(st.unrealized))st.unrealized=sum(st.positions,false);
        if(finite(st.realized)&&finite(st.unrealized))st.total=st.realized+st.unrealized;

        int known=0,wins=0,sell=0;
        for(int i=0;i<st.executions.length();i++){
            JSONObject r=st.executions.optJSONObject(i);if(r==null)continue;
            String side=r.optString("side",r.optString("type","")).toUpperCase(Locale.ROOT);
            if(side.contains("SELL")||side.contains("매도")){
                sell++;double v=num(r,"net_profit","net_realized","net_pnl","pnl","profit");
                if(finite(v)){known++;if(v>0)wins++;}
            }
        }
        st.closed=sell;if(known>0)st.win=wins*100.0/known;
        double frameWin=DashboardCountPolicyV0980.positionWinRate(st.executions);if(finite(frameWin))st.win=frameWin;           // 0.9.8: per position, not per SELL row
        if(p!=null){double hubFrameWin=num(p,"win_rate");if(finite(hubFrameWin))st.win=hubFrameWin;}   // whole-ledger rate of the hub wins over the 10,000-row preview
        st.candidates=0;st.bought=0;st.confirmed=0;st.hits=0;
        if(!st.flowKnown){
            st.flowPending=st.pending.length();
            st.flowHolding=st.positions.length();
            st.flowSold=st.closed;
            st.flowBought=Math.max(st.flowHolding+st.flowSold,st.bought);
        }
        reconcileStockHolding(st,m);
        normalizeFreshZeroPnl(st);
        return st;
    }

    private double[] trendValues(JSONArray executions){
        java.util.ArrayList<Double> pts=new java.util.ArrayList<>();double cum=0;
        if(executions==null)return new double[0];
        for(int i=executions.length()-1;i>=0;i--){
            JSONObject r=executions.optJSONObject(i);if(r==null)continue;
            String side=r.optString("side",r.optString("type","")).toUpperCase(Locale.ROOT);
            if(!(side.contains("SELL")||side.contains("매도")))continue;
            double v=num(r,"net_profit","net_realized","net_pnl","pnl","profit");if(!finite(v))continue;
            cum+=v;pts.add(cum);if(pts.size()>=60)break;
        }
        double[] out=new double[pts.size()];for(int i=0;i<pts.size();i++)out[i]=pts.get(i);return out;
    }

    private String tfLabel(String tf){
        if("5m".equals(tf))return "5분";
        if("30m".equals(tf))return "30분";
        if("60m".equals(tf))return "1시간";
        if("day".equals(tf))return "일봉";
        return tf;
    }

    private String holdingFrameBadge(JSONObject row,String sourceStrategy){
        // Display the real wallet timeframe IN the former holding-status
        // square, not repeated after the symbol. GMO/CW have no bar frame.
        String frame=timeFrameOf(row);
        if("5m".equals(frame))return "5분";
        if("30m".equals(frame))return "30분";
        if("60m".equals(frame))return "60분";
        if("day".equals(frame))return "일봉";
        if("gmo".equals(sourceStrategy))return "수급";
        if("close".equals(sourceStrategy))return "종가";
        return "—";
    }

    private static String[][] strategyTable(String m){
        return "stock".equals(m)
            ?new String[][]{{"at","기준봉"},{"ma","MA"},{"close","종가베팅"},{"gmo","수급매매"},{"trend","마켓트렌드"}}
            :new String[][]{{"swap","스와핑"},{"panic","마켓패닉"},{"general","기준봉"},{"sref","기준봉(S)"},{"ma","MA"},{"sma","MA(S)"},{"trend","마켓트렌드"}};
    }

    /** 1.4.2 (owner 2026-12-06, "폐기하라고"): the discarded reference-bar strategies are gone from every list - no exception for open positions here. */
    private String[][] strategyList(String m){
        java.util.ArrayList<String[]> out=new java.util.ArrayList<>();
        for(String[] d:strategyTable(m))if(!isDiscardedStrategy(m,d[0]))out.add(d);
        return out.toArray(new String[0][]);
    }

    /** 1.4.2: the strategies of the DASHBOARD (tabs, integrated home): no discarded strategy and no virtual coin short (owner: 코인숏은 대시보드에서 띄우지마). */
    private String[][] dashboardList(String m){
        java.util.ArrayList<String[]> out=new java.util.ArrayList<>();
        for(String[] d:strategyList(m))if(!isShortStrategy(d[0]))out.add(d);
        return out.toArray(new String[0][]);
    }

    /** Holdings / waiting lists only: a position or waiting order of a discarded strategy that is still open stays listed (an open position must never become invisible) - never on the dashboard. */
    private String[][] strategyListHeld(String m){
        java.util.ArrayList<String[]> out=new java.util.ArrayList<>();
        for(String[] d:strategyTable(m))if(!isDiscardedStrategy(m,d[0])||discardedStillHeld(m,d[0]))out.add(d);
        return out.toArray(new String[0][]);
    }

    /** 1.3.5 (owner 2026-12-06, "scrap it, do not label it"): the discarded reference-bar strategy of coins and stocks is not a strategy of the screens any more - no tab, no tile, no label. */
    private static boolean isDiscardedStrategy(String m,String s){return ("coin".equals(m)&&"general".equals(s))||("coin".equals(m)&&"trend".equals(s))||("stock".equals(m)&&"at".equals(s));}   // 1.6.5: the coin MarketTrend is the third sleeve of 마켓패닉 (its trades are listed and summed THERE); a position of its own still open stays visible in the holdings list

    /** Used by strategyListHeld only: a position or a waiting order of the discarded strategy that is still open stays visible in the holdings list until it is closed. */
    private boolean discardedStillHeld(String m,String s){
        try{
            UiSnapshot snap=uiSnapshot;
            Stats st=snap==null||snap.totals==null?null:snap.totals.get(m+"/"+s);
            return st!=null&&((st.positions!=null&&st.positions.length()>0)||(st.pending!=null&&st.pending.length()>0));
        }catch(Throwable ignored){return false;}
    }

    /** 1.1.5 (#239): the virtual-short strategies 기준봉(S) / MA(S) (Bybit public data, own ledgers). */
    private static boolean isShortStrategy(String s){return "sref".equals(s)||"sma".equals(s);}

    private double sum(JSONArray a,boolean sellsOnly){
        double t=0;boolean known=false;
        for(int i=0;i<a.length();i++){JSONObject r=a.optJSONObject(i);if(r==null)continue;
            if(sellsOnly){String side=r.optString("side",r.optString("type","")).toUpperCase(Locale.ROOT);if(!(side.contains("SELL")||side.contains("매도")))continue;}
            double v=num(r,sellsOnly?new String[]{"net_profit","net_realized","net_pnl","pnl","profit"}:new String[]{"net_pnl","unrealized_pnl","pnl","paper_pnl"});
            if(finite(v)){t+=v;known=true;}
        }
        return known?t:Double.NaN;
    }

    private boolean bool(JSONObject r,String... keys){
        for(String k:keys)if(r.has(k)&&!r.isNull(k)){
            Object v=r.opt(k);
            if(v instanceof Boolean)return (Boolean)v;
            String raw=String.valueOf(v).trim().toLowerCase(Locale.ROOT);
            // 'NOT_FILLED', 'UNFILLED', 'NO_FILL' and 'FALSE' are negative,
            // never actual BUY fills. Do not reclassify virtual research rows.
            if(raw.equals("1")||raw.equals("true")||raw.equals("yes")||
               raw.equals("filled")||raw.equals("completed")||
               raw.equals("매수완료")||raw.equals("체결완료"))return true;
            if(raw.equals("0")||raw.equals("false")||raw.equals("no")||
               raw.equals("not_filled")||raw.equals("unfilled")||
               raw.equals("no_fill")||raw.equals("pending")||
               raw.equals("미체결")||raw.equals("미매수"))return false;
        }
        return false;
    }

    private Boolean target(JSONObject r){
        String[] keys={"target_hit","hit_target","target_reached","goal_hit","reached","touched_target","success","prebuy_target_touched_at"};
        for(String k:keys)if(r.has(k)&&!r.isNull(k)){
            Object v=r.opt(k);if(v instanceof Boolean)return (Boolean)v;
            String s=String.valueOf(v).trim().toLowerCase(Locale.ROOT);if(s.isEmpty())continue;
            if("1".equals(s)||s.contains("true")||s.contains("hit")||s.contains("reach")||s.contains("success")||s.contains("도달")||s.contains("성공"))return true;
            if("0".equals(s)||s.contains("false")||s.contains("fail")||s.contains("실패"))return false;
        }return null;
    }

    private void render(){
        if(content==null)return;
        livePriceBindings.clear();
        content.removeAllViews();
        // A stale local snapshot must never look like the CURRENT ledger
        // after anti-rollback has stopped trading. No apparent old holdings,
        // false P&L or manual exit button may be displayed as executable.
        String ledgerBlock=getSharedPreferences("artitrade_ledger_guard_v002",
            MODE_PRIVATE).getString("blocked_reason","");
        if(!ledgerBlock.isEmpty()){
            TextView warning=text("원장 무결성 오류 · 매매 중단",19);
            warning.setTextColor(Color.rgb(255,145,155));
            warning.setPadding(dp(10),dp(20),dp(10),dp(8));
            content.addView(warning);
            String releaseWhy=getSharedPreferences("artitrade_ledger_guard_v002",
                MODE_PRIVATE).getString("release_reason_v0850","");
            TextView detail=text("체결기록이 이전 상태로 변경되었을 수 있어 "+
                "원장 복원과 전략 실행을 차단했습니다. 기존 기록을 자동 덮어쓰지 않습니다."+
                (releaseWhy.isEmpty()?"":"\n\n재검증 결과: "+releaseWhy),13);
            detail.setTextColor(PremiumUi.MUTED);
            detail.setPadding(dp(10),0,dp(10),dp(12));
            content.addView(detail);
            return;
        }
        updateHeader();
        if(integratedMode){
            if("positions".equals(page))renderIntegratedPositions();
            else if("daily".equals(page))renderDailyProfit();
            else if("analysis".equals(page))renderAnalysisTab();
            else renderIntegratedHome();
        }
        else if("market".equals(page))renderMarket();
        else if("home".equals(page))renderHome();
        else if("positions".equals(page))renderList("보유 종목",stats(market,strategy).positions,"positions");
        else if("pending".equals(page)){
            // 0.9.8 (#221): the stock MarketTrend wait window uses the same card list as the other strategies and holds only armed
            // watches (real buy candidates); the coin window keeps the RSI pre-observation list.
            if("trend".equals(strategy)&&"stock".equals(market))renderList("매수 대기 · 중심선 상향 마감 대기",stats(market,strategy).pending,"pending");
            else if("trend".equals(strategy))renderTrendWatchPending();
            else if("ma".equals(strategy))renderMaEntryObservations();
            else renderList("매수 대기",stats(market,strategy).pending,"pending");
        }
        else if("executions".equals(page))renderList("체결 이력",stats(market,strategy).executions,"executions");
        else if("operation".equals(page))renderOperation();
        else if("research".equals(page)||"analysis".equals(page)||"daily".equals(page))renderHome(); // 0.9.9: no AI tab per market any more
        else if("scores".equals(page))renderScores();
        else if("errors".equals(page))renderHome(); // no error history table
        else if("policyHistory".equals(page))renderPolicyHistory();
        else renderMore();
        // 0.9.8 (#221): soft entrance of the dashboard-type pages (not holdings / waiting / fills lists), once per page, not at every refresh
        if(!"positions".equals(page)&&!"pending".equals(page)&&!"executions".equals(page))
            entranceMotion((integratedMode?"I":market+"/"+strategy)+"/"+page);
    }

    private String lastEntranceKey="";
    /** Cards fade and rise a few dp one after another. Skipped when the system animation scale is 0; a refresh of the same page does not replay it. */
    private void entranceMotion(String key){
        if(content==null||key.equals(lastEntranceKey))return;
        lastEntranceKey=key;
        float scale;
        try{scale=android.provider.Settings.Global.getFloat(getContentResolver(),
            android.provider.Settings.Global.ANIMATOR_DURATION_SCALE,1f);}catch(Exception ignored){scale=1f;}
        if(scale<=0f)return;
        int count=Math.min(content.getChildCount(),12);
        for(int i=0;i<count;i++){
            View card=content.getChildAt(i);
            card.setAlpha(0f);
            card.setTranslationY(dp(10));
            card.animate().alpha(1f).translationY(0f).setStartDelay(i*26L).setDuration(220L)
                .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
        }
    }

    // 0.7.7: MA waiting tab = the reference-bar style cards. Real waiting orders first, then every symbol whose MA120 slopes down while at least
    // 3 of the 4 short MA lines (5/10/20/60) slope up right now. No pre-watch / 10-2 s / not-entered lists. Stopped frames are not listed.
    private void renderMaEntryObservations(){
        renderList("MA 매수대기",stats(market,"ma").pending,"pending");
        JSONArray rows=null;
        try{
            android.content.SharedPreferences p=getSharedPreferences(MaWaitBridgeV0770.PREFS,MODE_PRIVATE);
            if(System.currentTimeMillis()-p.getLong("at",0L)<60000L){
                JSONObject o=new JSONObject(p.getString("state","{}"));
                rows=o.optJSONArray(market);
            }
        }catch(Throwable ignored){}
        java.util.ArrayList<JSONObject> shown=new java.util.ArrayList<>();
        for(int i=0;rows!=null&&i<rows.length();i++){
            JSONObject r=rows.optJSONObject(i);
            if(r==null||strategyStopped("ma",r.optString("tf","")))continue;
            shown.add(r);
        }
        TextView head=text("MA 매수 임박 · 120선 하락 · 4개 선 중 3개 이상 상승 · "+shown.size()+"건",15);
        head.setTypeface(null,Typeface.BOLD);
        head.setPadding(dp(2),dp(14),0,dp(6));
        content.addView(head);
        if(shown.isEmpty()){
            empty("해당 종목 없음");
            return;
        }
        for(JSONObject r:shown){
            LinearLayout panel=card();
            panel.setPadding(dp(12),dp(10),dp(12),dp(10));
            LinearLayout top=new LinearLayout(this);
            top.setOrientation(LinearLayout.HORIZONTAL);
            top.setGravity(Gravity.CENTER_VERTICAL);
            top.addView(tradeStage("대기",Color.rgb(68,59,34),Color.rgb(255,215,137)),new LinearLayout.LayoutParams(dp(64),dp(36)));
            String frame=r.optString("tf","");
            TextView symbol=text(r.optString("name",r.optString("code",""))+" · MA "+tfLabel(frame),16);
            symbol.setTypeface(null,Typeface.BOLD);
            symbol.setSingleLine(true);
            symbol.setEllipsize(android.text.TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams sym=new LinearLayout.LayoutParams(0,dp(36),1);
            sym.setMargins(dp(8),0,dp(8),0);
            top.addView(symbol,sym);
            int up=r.optInt("ma_up",0);
            TextView lines=text(up+"/4",19);
            lines.setTypeface(null,Typeface.BOLD);
            lines.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
            lines.setTextColor(up>=4?Color.rgb(62,224,181):Color.rgb(255,194,91));
            top.addView(lines,new LinearLayout.LayoutParams(dp(64),dp(36)));
            panel.addView(top,new LinearLayout.LayoutParams(-1,dp(38)));
            LinearLayout figures=new LinearLayout(this);
            figures.setOrientation(LinearLayout.HORIZONTAL);
            figures.setPadding(0,dp(7),0,dp(3));
            tradeMetricTile(figures,"상승 MA",up+"/4",true);
            tradeMetricTile(figures,"매수대기",formatMaybePrice(r,"limit_price","price"),true);
            tradeMetricTile(figures,"목표가",formatMaybePrice(r,"first_target","target"),false);
            tradeMetricTile(figures,"120선","하락",false);
            panel.addView(figures,new LinearLayout.LayoutParams(-1,dp(64)));
            TextView watched=text("관측 현재가 조회 중",12);
            watched.setTextColor(PremiumUi.TEXT);
            TextView observed=quoteDot();
            LinearLayout watchRow=new LinearLayout(this);
            watchRow.setGravity(Gravity.CENTER_VERTICAL);
            watchRow.addView(watched);
            LinearLayout.LayoutParams dotLp=new LinearLayout.LayoutParams(dp(16),dp(16));
            dotLp.setMargins(dp(6),0,0,0);
            watchRow.addView(observed,dotLp);
            panel.addView(watchRow);
            bindFastVisiblePrice(r,market,watched,observed,"관측 현재가 ","");
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.setMargins(0,0,0,dp(6));
            content.addView(panel,lp);
        }
    }

    // 0.7.7: a stopped strategy (whole) or stopped time frame is not shown in any waiting list. `ui` = the screen's strategy id.
    private boolean strategyStopped(String ui,String frame){
        try{
            JSONObject r=new JSONObject(getSharedPreferences(MaWaitBridgeV0770.PAUSE_PREFS,MODE_PRIVATE).getString("result","{}"));
            if(!r.optBoolean("ok",false))return false;
            JSONArray rows=r.getJSONObject("state").getJSONObject("markets").optJSONArray(market);
            String id="general".equals(ui)?"reference":ui;
            for(int i=0;rows!=null&&i<rows.length();i++){
                JSONObject row=rows.optJSONObject(i);
                if(row==null||!id.equals(row.optString("id")))continue;
                if(row.optBoolean("paused",false))return true;
                JSONArray stopped=row.optJSONArray("paused_frames");
                for(int k=0;stopped!=null&&k<stopped.length();k++)
                    if(frame!=null&&frame.equals(stopped.optString(k)))return true;
                return false;
            }
        }catch(Throwable ignored){}
        return false;
    }

    private void renderTrendWatchPending(){
        // Distinguish live RSI observation from a broker order or virtual buy.
        // The RSI WatchBook lives in market_trend_watch, NOT the trend
        // broker wallet (whose pending is correctly empty for FOK orders).
        // Never treat these observed symbols as placed or executable orders.
        JSONObject local=copyCache().optJSONObject("local_records");
        JSONObject watch=local==null?null:local.optJSONObject("market_trend_watch");
        JSONArray pending=watch==null?null:watch.optJSONArray(market);
        if(pending==null)pending=stats(market,"trend").pending;
        TextView title=text("마켓트렌드 · 진행봉 RSI 사전관측 (매수후보 아님)",17);
        title.setTypeface(null,Typeface.BOLD);
        content.addView(title);
        JSONObject trendDiag=local==null?null:local.optJSONObject("market_trend_status");
        JSONObject marketDiag=trendDiag==null?null:trendDiag.optJSONObject(market);
        if(pending.length()==0){
            empty("매수대기 종목 없음");
            return;
        }
        for(int i=0;i<pending.length();i++){
            JSONObject row=pending.optJSONObject(i);
            if(row==null||"5m".equals(timeFrameOf(row))
                ||!"WATCH_PENDING".equals(row.optString("status",""))
                ||strategyStopped("trend",timeFrameOf(row)))continue;
            LinearLayout panel=card();
            String symbol=row.optString("code","종목 미확인");
            panel.addView(text(symbol+" · "+tfLabel(timeFrameOf(row)),17));
            double rsi=row.optDouble("rsi20_live",Double.NaN);
            String rsiText="진행봉 관측 RSI20 "+(finite(rsi)?number(rsi):"미수신")+
                " · 현재가 ";
            TextView priceView=text(rsiText+formatMaybeMoney(row,"price"),13);
            panel.addView(priceView);
            TextView observed=quoteDot();
            panel.addView(observed,new LinearLayout.LayoutParams(dp(16),dp(16)));
            bindFastVisiblePrice(row,market,priceView,observed,rsiText,"");
            panel.addView(text("진입 재무장 "+(row.optBoolean("armed",false)?"완료":"대기")+
                " · RSI30 관측 "+(row.optBoolean("touched_30",false)?"있음":"없음")+
                "",11));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.setMargins(0,0,0,dp(9));
            content.addView(panel,lp);
        }
    }

    private LinearLayout marketEvidenceCard(JSONObject factor,boolean crypto){
        LinearLayout tile=card();
        tile.setPadding(dp(9),dp(7),dp(8),dp(6));
        tile.setOrientation(LinearLayout.VERTICAL);
        TextView name=text(factor.optString("name","근거 미기록"),11);
        name.setTextColor(Color.rgb(168,193,219));
        name.setMaxLines(2);
        tile.addView(name);
        // The impact is always the signed contribution: -100..+100.
        // The raw value remains an observation, not the market score.
        double impact=factor.optDouble("impact",Double.NaN);
        String display=finite(impact)?
            String.format(Locale.KOREA,"%+.1f / ±100",impact):"점수 미기록";
        TextView metric=text(display,15);
        metric.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        metric.setTextColor(impact<0?Color.rgb(253,145,155):
            impact>0?Color.rgb(119,229,180):Color.rgb(229,237,253));
        tile.addView(metric);
        double observed=factor.optDouble("value",Double.NaN);
        if(finite(observed)){
            TextView raw=text((crypto?"기초지표 ":"관측값 ")+
                String.format(Locale.KOREA,"%+.2f",observed),10);
            raw.setTextColor(PremiumUi.MUTED);
            tile.addView(raw);
        }
        return tile;
    }

    private java.util.List<AnalysisV0990.Trade> marketTrades(String m){
        java.util.ArrayList<AnalysisV0990.Trade> all=new java.util.ArrayList<>();
        try{for(String[] def:strategyList(m)){
            if(isShortStrategy(def[0]))continue;                                 // 1.3.2: the virtual shorts are not part of the market result
            all.addAll(AnalysisV0990.trades(stats(m,def[0]).executions));
        }}catch(Exception ignored){}
        return all;
    }

    private LinearLayout marketResearchPanel(String which,JSONObject snapshot){
        boolean crypto="coin".equals(which);
        LinearLayout panel=card();
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(11),dp(9),dp(11),dp(9));
        TextView heading=text(crypto?"코인 시장":"주식 시장",19);
        heading.setTypeface(null,Typeface.BOLD);
        heading.setTextColor(PremiumUi.TEXT);
        panel.addView(heading);
        if(snapshot==null)snapshot=new JSONObject();
        final JSONObject data=snapshot;
        String status=data.optString("status","수집 대기");
        TextView state=text(status,12);
        state.setTextColor(Color.rgb(159,191,225));
        state.setMaxLines(2);
        panel.addView(state);
        MarketRegimeGraphicView gauge=new MarketRegimeGraphicView(this);
        gauge.setScore(data);
        panel.addView(gauge,new LinearLayout.LayoutParams(-1,dp(105)));
        long at=data.optLong("asof",0L);
        if(at>0){
            TextView updated=text("갱신 "+formatKst(at*1000L),11);
            updated.setTextColor(PremiumUi.MUTED);
            panel.addView(updated);
        }

        TextView bandTitle=text("매수 시점 점수 구간별 평균 손익률",16);
        bandTitle.setTypeface(null,Typeface.BOLD);
        bandTitle.setPadding(0,dp(10),0,dp(8));
        panel.addView(bandTitle);
        LinearLayout labels=new LinearLayout(this);
        labels.setGravity(Gravity.CENTER_VERTICAL);
        TextView bandHeader=text("시장점수",13);
        bandHeader.setTextColor(PremiumUi.MUTED);
        labels.addView(bandHeader,new LinearLayout.LayoutParams(0,dp(30),1));
        TextView changeHeader=text("매수 후 평균 손익",13);
        changeHeader.setTextColor(PremiumUi.MUTED);
        changeHeader.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        labels.addView(changeHeader,new LinearLayout.LayoutParams(0,dp(30),1));
        TextView durationHeader=text("관측시간",13);
        durationHeader.setTextColor(PremiumUi.MUTED);
        durationHeader.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        labels.addView(durationHeader,new LinearLayout.LayoutParams(0,dp(30),1));
        panel.addView(labels);
        JSONArray groups=data.optJSONArray("bands");
        AnalysisV0990.Result bandStats=AnalysisV0990.analyse(marketTrades(crypto?"coin":"stock"));
        String[] marketBands={
            "-100~-81","-80~-61","-60~-41","-40~-21","-20~-1",
            "0~19","20~39","40~59","60~79","80~100"
        };
        for(String band:marketBands){
            JSONObject found=null;
            if(groups!=null)for(int j=0;j<groups.length();j++){
                JSONObject entry=groups.optJSONObject(j);
                if(entry!=null&&band.equals(entry.optString("band"))){
                    found=entry;break;
                }
            }
            boolean active=band.equals(data.optString("active_band",""));
            LinearLayout line=new LinearLayout(this);
            line.setOrientation(LinearLayout.HORIZONTAL);
            line.setGravity(Gravity.CENTER_VERTICAL);
            line.setPadding(dp(4),dp(2),dp(4),dp(2));
            line.setBackground(bg(active?PremiumUi.SURFACE_HIGH:
                Color.TRANSPARENT,active?PremiumUi.LINE:Color.TRANSPARENT,6));
            TextView interval=text(band,14);
            interval.setTextColor(active?Color.rgb(103,223,185):Color.rgb(188,210,233));
            if(active)interval.setTypeface(null,Typeface.BOLD);
            line.addView(interval,new LinearLayout.LayoutParams(0,dp(33),1));
            // 1.0.4 (owner 12-04): the average is by the score AT THE BUY of each finished trade (a trade bought at -100 that ended +3 % counts +3 % for -100~-81);
            // the former "how far held positions moved while the band was active" figures are discarded.
            AnalysisV0990.Bucket tradeBand=bandStats.byBuyScore.get(band);
            boolean hasReturn=tradeBand!=null&&tradeBand.pctN>0;
            double delta=hasReturn?tradeBand.avgPct():0;
            String deltaString=hasReturn?
                String.format(Locale.KOREA,"%+.2f%% (%d건)",delta,tradeBand.n):"—";
            TextView change=text(deltaString,15);
            change.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            change.setTypeface(null,Typeface.BOLD);
            if(hasReturn)change.setTextColor(delta>=0?
                Color.rgb(90,223,183):Color.rgb(255,133,149));
            line.addView(change,new LinearLayout.LayoutParams(0,dp(33),1));
            double hours=found==null?0:found.optDouble("observed_seconds",0)/3600.0;
            String hourText=hours>0&&hours<0.1?
                String.format(Locale.KOREA,"%.2f시간",hours):
                String.format(Locale.KOREA,"%.1f시간",hours);
            TextView hoursView=text(hourText,14);
            hoursView.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            hoursView.setTextColor(PremiumUi.MUTED);
            line.addView(hoursView,new LinearLayout.LayoutParams(0,dp(33),1));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(38));
            lp.setMargins(0,dp(1),0,0);
            panel.addView(line,lp);
        }
        return panel;
    }

    private JSONObject lateScore(JSONObject kept,long ageMs,String label){
        try{
            JSONObject copy=new JSONObject(kept.toString());
            String old=copy.optString("status","");
            copy.put("status",label+" 시장점수 전달 지연 · "+(ageMs/1000)+"초 전 값"+(old.isEmpty()?"":" · "+old));
            return copy;
        }catch(Exception e){return kept;}
    }

    private void renderMarket(){
        TextView title=text("시장 점수",21);
        title.setTypeface(null,Typeface.BOLD);
        content.addView(title);
        JSONObject local=uiSnapshot.packet.optJSONObject("local_records");
        JSONObject research=local==null?null:local.optJSONObject("market_research");
        JSONObject stock=research==null?null:research.optJSONObject("stock");
        JSONObject coin=research==null?null:research.optJSONObject("coin");
        // Screen-only independent score route. Real execution history still
        // joins the ORIGINAL market_research_v033.sqlite3 score_events ledger.
        JSONObject scorePlane=uiSnapshot.packet.optJSONObject("market_score_plane_v005");
        if(scorePlane!=null&&"ARTITRADE_MARKET_SCORE_PLANE_V005".equals(
                scorePlane.optString("schema",""))){
            long written=uiSnapshot.packet.optLong("market_score_plane_v005_at",0L);
            long age=System.currentTimeMillis()-written;
            if(written>0L&&age>=-3000L&&age<=25000L){
                stock=scorePlane.optJSONObject("stock");
                coin=scorePlane.optJSONObject("coin");
            }else if(written>0L&&age>25000L&&age<=600000L&&scorePlane.optJSONObject("stock")!=null
                    &&scorePlane.optJSONObject("coin")!=null){
                // 0.8.9: a late delivery shows the last delivered score WITH its age instead of a blank "자료 미수신".
                stock=lateScore(scorePlane.optJSONObject("stock"),age,"주식");
                coin=lateScore(scorePlane.optJSONObject("coin"),age,"코인");
            }else{
                stock=new JSONObject();
                coin=new JSONObject();
                try{
                    stock.put("status","주식 시장점수 전달 지연 · 상태 확인 중");
                    stock.put("stale",true);
                    coin.put("status","코인 시장점수 전달 지연 · 상태 확인 중");
                    coin.put("stale",true);
                }catch(Exception ignored){}
            }
        }
        boolean wide=getResources().getConfiguration().screenWidthDp>=720;
        LinearLayout panels=new LinearLayout(this);
        panels.setOrientation(wide?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        LinearLayout first=marketResearchPanel("stock",stock);
        LinearLayout second=marketResearchPanel("coin",coin);
        if(wide){
            panels.addView(first,new LinearLayout.LayoutParams(0,-2,1));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);
            lp.setMargins(dp(7),0,0,0);
            panels.addView(second,lp);
        }else{
            panels.addView(first,new LinearLayout.LayoutParams(-1,-2));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.setMargins(0,dp(7),0,0);
            panels.addView(second,lp);
        }
        content.addView(panels,new LinearLayout.LayoutParams(-1,-2));
    }


    private static final class IntegratedHolding {
        final String scopeMarket,scopeStrategy;
        final JSONObject row;
        IntegratedHolding(String m,String s,JSONObject r){
            scopeMarket=m;scopeStrategy=s;row=r;
        }
    }
    private java.util.List<IntegratedHolding> integratedHoldings(){
        java.util.ArrayList<IntegratedHolding> all=new java.util.ArrayList<>();
        java.util.HashSet<String> seen=new java.util.HashSet<>();
        for(String m:new String[]{"stock","coin"}){
            for(String[] def:strategyListHeld(m)){
                String s=def[0];
                JSONArray pos=stats(m,s).positions;
                for(int i=0;i<pos.length();i++){
                    JSONObject r=pos.optJSONObject(i);
                    if(r==null)continue;
                    String status=r.optString("status","").toUpperCase(Locale.ROOT);
                    if("CLOSED".equals(status)||"SOLD".equals(status)||
                       "RESET_B_V1".equals(status))continue;
                    double qty=num(r,"qty","quantity","holding_qty");
                    if(finite(qty)&&qty<=0)continue;
                    String id=r.optString("id",r.optString("position_id","row_"+i));
                    // 0.3.7: every supply-demand (gmo) position carries the placeholder id -1, so two
                    // holdings shared one key and the second (e.g. 하림지주) vanished from the integrated
                    // dashboard / holdings. The immutable position uid, else the code, tells them apart.
                    String uid=r.optString("position_uid","").trim();
                    String who=uid.isEmpty()?r.optString("code",r.optString("market","")):uid;
                    String key=m+"/"+s+"/"+timeFrameOf(r)+"/"+id+"/"+who;
                    if(seen.add(key))all.add(new IntegratedHolding(m,s,r));
                }
            }
        }
        return all;
    }
    private void integratedTextLine(LinearLayout parent,String label,String value,int size){
        LinearLayout line=new LinearLayout(this);
        line.setOrientation(LinearLayout.HORIZONTAL);
        line.setGravity(Gravity.CENTER_VERTICAL);
        TextView t=text(label,12);
        t.setTextColor(PremiumUi.MUTED);
        line.addView(t,new LinearLayout.LayoutParams(0,dp(24),1));
        TextView v=text(value,size);
        v.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        line.addView(v,new LinearLayout.LayoutParams(-2,dp(24)));
        parent.addView(line);
    }
    private String scopeTitle(String m,String s){
        for(String[] opt:strategyListHeld(m))
            if(opt[0].equals(s))return ("stock".equals(m)?"주식 ":"코인 ")+opt[1];
        return ("stock".equals(m)?"주식 ":"코인 ")+s;
    }
    private LinearLayout integratedTrend(RealizedTrend.Series series,String caption,int heightDp){
        LinearLayout c=card();
        c.setPadding(dp(6),dp(6),dp(6),dp(4));
        PnlSparklineView chart=new PnlSparklineView(this);
        chart.setSeries(series==null?
            new RealizedTrend.Series(new long[0],new double[0]):series,caption);
        c.addView(chart,new LinearLayout.LayoutParams(-1,dp(heightDp-12)));
        return c;
    }
    private final android.widget.TextView[] linkLabels=new android.widget.TextView[4];
    private final View[] linkDots=new View[4];

    /** 0.10.3 (#226): small status marks (dot + short name) for internet / Upbit / Kiwoom, in the header between the version and the clock; 1.4.5 (owner 12-07): + Bybit (swapping short leg).
     * Colours as before: green ok, amber slow, red down, grey closed or unknown. Replaces the large emoji row of the integrated page. */
    private LinearLayout buildLinkChips(){
        LinearLayout row=new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        String[] names={"인터넷","업비트","키움","바이비트"};
        for(int i=0;i<4;i++){
            View dot=new View(this);
            LinearLayout.LayoutParams dl=new LinearLayout.LayoutParams(dp(6),dp(6));
            dl.setMargins(i==0?0:dp(7),0,dp(3),0);
            row.addView(dot,dl);
            TextView label=new TextView(this);
            label.setText(names[i]);
            label.setTextSize(10);
            label.setSingleLine(true);
            label.setIncludeFontPadding(false);
            row.addView(label,new LinearLayout.LayoutParams(-2,-2));
            linkDots[i]=dot;linkLabels[i]=label;
        }
        paintLinkChips();
        return row;
    }

    private void paintLinkChips(){
        String[] states={"unk","unk","unk","unk"};
        try{
            android.content.SharedPreferences p=getSharedPreferences(LinkStatusBridgeV0760.PREFS,MODE_PRIVATE);
            if(System.currentTimeMillis()-p.getLong("at",0L)<90000L){
                JSONObject o=new JSONObject(p.getString("state","{}"));
                states[0]=o.optString("internet","unk");states[1]=o.optString("upbit","unk");states[2]=o.optString("kiwoom","unk");
                states[3]=o.optString("bybit","unk");
            }
        }catch(Throwable ignored){}
        for(int i=0;i<4;i++){
            if(linkDots[i]==null||linkLabels[i]==null)continue;
            String st=states[i];
            int color="ok".equals(st)?Color.rgb(62,224,181):"slow".equals(st)?Color.rgb(255,194,91)
                :("down".equals(st)||"bad".equals(st))?Color.rgb(255,119,133):PremiumUi.MUTED;
            GradientDrawable d=new GradientDrawable();
            d.setShape(GradientDrawable.OVAL);
            d.setColor(color);
            linkDots[i].setBackground(d);
            linkLabels[i].setTextColor(PremiumUi.MUTED);
            linkLabels[i].setContentDescription(linkLabels[i].getText()+" "+("ok".equals(st)?"정상":"slow".equals(st)?"느림":("down".equals(st)||"bad".equals(st))?"끊김":"확인 불가"));
        }
    }

    // 0.7.6: three symbols, no text: internet / Upbit / Kiwoom. ● ok  ◐ slow  ✕ down  ☾ market closed  ○ cannot be judged (the internet is the cause).
    private View linkStatusRow(){
        LinearLayout row=new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER);
        row.setPadding(dp(4),dp(2),dp(4),dp(8));
        String internet="unk",upbit="unk",kiwoom="unk";
        try{
            android.content.SharedPreferences p=getSharedPreferences(LinkStatusBridgeV0760.PREFS,MODE_PRIVATE);
            if(System.currentTimeMillis()-p.getLong("at",0L)<90000L){
                JSONObject o=new JSONObject(p.getString("state","{}"));
                internet=o.optString("internet","unk");
                upbit=o.optString("upbit","unk");
                kiwoom=o.optString("kiwoom","unk");
            }
        }catch(Throwable ignored){}
        row.addView(linkChip("\uD83D\uDCF6",internet));
        row.addView(linkChip("\uD83E\uDE99",upbit));
        row.addView(linkChip("\uD83D\uDCC8",kiwoom));
        return row;
    }

    private View linkChip(String icon,String state){
        String mark;int color;
        if("ok".equals(state)){mark="\u25CF";color=Color.rgb(62,224,181);}
        else if("slow".equals(state)){mark="\u25D0";color=Color.rgb(255,194,91);}
        else if("down".equals(state)||"bad".equals(state)){mark="\u2715";color=Color.rgb(255,119,133);}
        else if("closed".equals(state)){mark="\u263E";color=PremiumUi.MUTED;}
        else{mark="\u25CB";color=PremiumUi.MUTED;}
        TextView t=new TextView(this);
        t.setText(icon+" "+mark);
        t.setTextSize(20);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        t.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));
        return t;
    }

    // ---- 0.9.9 (#222): integrated "일별수익" (daily profit calendar) and "분석" tabs -----------------------------------
    private String dailyScope="all",dailyStrategy="all";
    private java.time.YearMonth dailyMonth=null;
    private boolean dailyYear=false;
    private String analysisScope="all",analysisStrategy="all";

    private LinearLayout chipRow(String[][] items,String selected,java.util.function.Consumer<String> pick){
        LinearLayout row=new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for(String[] item:items){
            final String key=item[0];
            Button chip=button(item[1],key.equals(selected),()->pick.accept(key));
            chip.setTextSize(12);
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(34),1);
            if(row.getChildCount()>0)lp.setMargins(dp(5),0,0,0);
            row.addView(chip,lp);
        }
        return row;
    }

    private String[][] scopeChips(){return new String[][]{{"all","통합"},{"stock","주식"},{"coin","코인"}};}

    private View strategyChips(String scope,String selected,java.util.function.Consumer<String> pick){
        java.util.ArrayList<String[]> items=new java.util.ArrayList<>();
        items.add(new String[]{"all","전체"});
        for(String[] def:strategyList(scope))items.add(new String[]{def[0],def[1]});
        HorizontalScrollView scroller=new HorizontalScrollView(this);
        scroller.setHorizontalScrollBarEnabled(false);
        LinearLayout row=new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for(String[] item:items){
            final String key=item[0];
            Button chip=button(item[1],key.equals(selected),()->pick.accept(key));
            chip.setTextSize(12);
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(item[1].length()>4?96:72),dp(32));
            if(row.getChildCount()>0)lp.setMargins(dp(5),0,0,0);
            row.addView(chip,lp);
        }
        scroller.addView(row);
        return scroller;
    }

    private boolean inScope(String scope,String strategyKey,String m,String s){
        // 1.3.2 (owner 12-06): 기준봉(S) / MA(S) are only viewable. Every combined view (통합, 코인 + 전체) leaves them out; only an explicit pick of the short chip shows its own values.
        if(isShortStrategy(s))return "coin".equals(m)&&scope.equals(m)&&s.equals(strategyKey);
        if(!"all".equals(scope)&&!scope.equals(m))return false;
        return "all".equals(scope)||"all".equals(strategyKey)||strategyKey.equals(s);
    }

    private void renderDailyProfit(){
        final java.time.LocalDate today=java.time.LocalDate.now(RealizedTrend.KST);
        if(dailyMonth==null)dailyMonth=java.time.YearMonth.from(today);
        java.util.Map<java.time.LocalDate,DailyProfitV0990.Day> days=new java.util.TreeMap<>();
        int loaded=0;
        boolean truncated=false;
        for(String m:new String[]{"stock","coin"})
            for(String[] def:strategyList(m))
                if(inScope(dailyScope,dailyStrategy,m,def[0])){
                    loaded+=DailyProfitV0990.add(days,stats(m,def[0]).executions);
                    JSONObject source=ledger(m,def[0]);
                    if(source!=null&&source.optBoolean("preview_truncated",false))truncated=true;
                }
        TextView title=text("일별 수익현황",20);
        title.setTypeface(null,Typeface.BOLD);
        content.addView(title,new LinearLayout.LayoutParams(-1,dp(30)));
        LinearLayout.LayoutParams chipLp=new LinearLayout.LayoutParams(-1,dp(34));
        chipLp.setMargins(0,dp(3),0,0);
        content.addView(chipRow(scopeChips(),dailyScope,k->{dailyScope=k;dailyStrategy="all";render();}),chipLp);
        if(!"all".equals(dailyScope)){
            LinearLayout.LayoutParams sLp=new LinearLayout.LayoutParams(-1,dp(32));
            sLp.setMargins(0,dp(5),0,0);
            content.addView(strategyChips(dailyScope,dailyStrategy,k->{dailyStrategy=k;render();}),sLp);
        }
        // period row: previous | label | next | day / month switch
        LinearLayout nav=new LinearLayout(this);
        nav.setGravity(Gravity.CENTER_VERTICAL);
        Button prev=button("◀",false,()->{dailyMonth=dailyYear?dailyMonth.minusYears(1):dailyMonth.minusMonths(1);render();});
        Button next=button("▶",false,()->{dailyMonth=dailyYear?dailyMonth.plusYears(1):dailyMonth.plusMonths(1);render();});
        TextView label=text(dailyYear?dailyMonth.getYear()+"년":dailyMonth.getYear()+"년 "+dailyMonth.getMonthValue()+"월",17);
        label.setGravity(Gravity.CENTER);
        label.setTypeface(null,Typeface.BOLD);
        nav.addView(prev,new LinearLayout.LayoutParams(dp(46),dp(34)));
        nav.addView(label,new LinearLayout.LayoutParams(0,dp(34),1));
        nav.addView(next,new LinearLayout.LayoutParams(dp(46),dp(34)));
        Button mode=button(dailyYear?"일별":"월별",false,()->{dailyYear=!dailyYear;render();});
        LinearLayout.LayoutParams modeLp=new LinearLayout.LayoutParams(dp(62),dp(34));
        modeLp.setMargins(dp(8),0,0,0);
        nav.addView(mode,modeLp);
        LinearLayout.LayoutParams navLp=new LinearLayout.LayoutParams(-1,dp(36));
        navLp.setMargins(0,dp(6),0,dp(4));
        content.addView(nav,navLp);

        java.util.Map<java.time.YearMonth,DailyProfitV0990.Day> months=DailyProfitV0990.monthly(days);
        DailyProfitV0990.Day shown;
        int profitDays=0,lossDays=0;
        if(dailyYear){
            shown=new DailyProfitV0990.Day();
            for(java.util.Map.Entry<java.time.YearMonth,DailyProfitV0990.Day> e:months.entrySet())
                if(e.getKey().getYear()==dailyMonth.getYear()){
                    shown.sum+=e.getValue().sum;shown.sells+=e.getValue().sells;
                    shown.wins+=e.getValue().wins;shown.losses+=e.getValue().losses;
                }
            for(java.util.Map.Entry<java.time.LocalDate,DailyProfitV0990.Day> e:days.entrySet())
                if(e.getKey().getYear()==dailyMonth.getYear()){if(e.getValue().sum>0)profitDays++;else if(e.getValue().sum<0)lossDays++;}
        }else{
            shown=months.get(dailyMonth);
            if(shown==null)shown=new DailyProfitV0990.Day();
            for(java.util.Map.Entry<java.time.LocalDate,DailyProfitV0990.Day> e:days.entrySet())
                if(java.time.YearMonth.from(e.getKey()).equals(dailyMonth)){if(e.getValue().sum>0)profitDays++;else if(e.getValue().sum<0)lossDays++;}
        }
        LinearLayout summary=card();
        summary.setPadding(dp(12),dp(7),dp(12),dp(7));
        TextView total=text((dailyYear?"연 합계  ":"월 합계  ")+WonFormat.signed(shown.sum),20);
        total.setTypeface(null,Typeface.BOLD);
        paintProfit(total,shown.sum);
        autoSingle(total,13,20);
        summary.addView(total,new LinearLayout.LayoutParams(-1,dp(28)));
        TextView facts=text("수익일 "+profitDays+" · 손실일 "+lossDays+" · 매도 "+shown.sells+"건 (이익 "+shown.wins+" · 손실 "+shown.losses+")",12);
        facts.setTextColor(PremiumUi.MUTED);
        summary.addView(facts,new LinearLayout.LayoutParams(-1,dp(20)));
        content.addView(summary,new LinearLayout.LayoutParams(-1,-2));

        if(dailyYear){
            for(int r=0;r<4;r++){
                LinearLayout line=new LinearLayout(this);
                for(int c=0;c<3;c++){
                    final java.time.YearMonth month=java.time.YearMonth.of(dailyMonth.getYear(),r*3+c+1);
                    DailyProfitV0990.Day d=months.get(month);
                    View cell=profitCell(month.getMonthValue()+"월",d,java.time.YearMonth.from(today).equals(month),dp(60));
                    cell.setOnClickListener(v->{dailyMonth=month;dailyYear=false;render();});
                    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(60),1);
                    if(c>0)lp.setMargins(dp(5),0,0,0);
                    line.addView(cell,lp);
                }
                LinearLayout.LayoutParams ll=new LinearLayout.LayoutParams(-1,dp(60));
                ll.setMargins(0,dp(5),0,0);
                content.addView(line,ll);
            }
        }else{
            LinearLayout head=new LinearLayout(this);
            String[] names={"일","월","화","수","목","금","토"};
            for(String name:names){
                TextView t=text(name,12);t.setGravity(Gravity.CENTER);t.setTextColor(PremiumUi.MUTED);
                head.addView(t,new LinearLayout.LayoutParams(0,dp(20),1));
            }
            LinearLayout.LayoutParams hl=new LinearLayout.LayoutParams(-1,dp(22));
            hl.setMargins(0,dp(8),0,0);
            content.addView(head,hl);
            int offset=dailyMonth.atDay(1).getDayOfWeek().getValue()%7;      // Sunday first
            int length=dailyMonth.lengthOfMonth();
            int rows=(offset+length+6)/7;
            for(int r=0;r<rows;r++){
                LinearLayout line=new LinearLayout(this);
                for(int c=0;c<7;c++){
                    int dayNumber=r*7+c-offset+1;
                    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(46),1);
                    if(c>0)lp.setMargins(dp(3),0,0,0);
                    if(dayNumber<1||dayNumber>length){line.addView(new View(this),lp);continue;}
                    final java.time.LocalDate date=dailyMonth.atDay(dayNumber);
                    final DailyProfitV0990.Day d=days.get(date);
                    View cell=profitCell(String.valueOf(dayNumber),d,date.equals(today),dp(46));
                    cell.setOnClickListener(v->android.widget.Toast.makeText(this,
                        date.getMonthValue()+"/"+date.getDayOfMonth()+"  확정 "+(d==null?"0원 · 매도 없음":
                            WonFormat.signed(d.sum)+" · 매도 "+d.sells+"건 (이익 "+d.wins+" · 손실 "+d.losses+")"),
                        android.widget.Toast.LENGTH_SHORT).show());
                    line.addView(cell,lp);
                }
                LinearLayout.LayoutParams ll=new LinearLayout.LayoutParams(-1,dp(46));
                ll.setMargins(0,dp(3),0,0);
                content.addView(line,ll);
            }
        }
        // 0.10.3 (#226): trend line of the realized profit below the calendar: day view = cumulative profit of the shown month day by day,
        // year view = cumulative profit month by month
        java.util.ArrayList<Long> chartTime=new java.util.ArrayList<>();
        java.util.ArrayList<Double> chartValue=new java.util.ArrayList<>();
        double running=0;
        if(dailyYear){
            for(int mo=1;mo<=12;mo++){
                java.time.YearMonth ym=java.time.YearMonth.of(dailyMonth.getYear(),mo);
                if(ym.isAfter(java.time.YearMonth.from(today)))break;
                DailyProfitV0990.Day d=months.get(ym);
                running+=d==null?0:d.sum;
                chartTime.add(ym.atDay(1).atStartOfDay(RealizedTrend.KST).toInstant().toEpochMilli());
                chartValue.add(running);
            }
        }else{
            int lastDay=dailyMonth.equals(java.time.YearMonth.from(today))?today.getDayOfMonth():dailyMonth.lengthOfMonth();
            if(dailyMonth.isAfter(java.time.YearMonth.from(today)))lastDay=0;
            for(int dd=1;dd<=lastDay;dd++){
                java.time.LocalDate date=dailyMonth.atDay(dd);
                DailyProfitV0990.Day d=days.get(date);
                running+=d==null?0:d.sum;
                chartTime.add(date.atStartOfDay(RealizedTrend.KST).toInstant().toEpochMilli());
                chartValue.add(running);
            }
        }
        long[] ct=new long[chartTime.size()];double[] cv=new double[chartTime.size()];
        for(int k=0;k<ct.length;k++){ct[k]=chartTime.get(k);cv[k]=chartValue.get(k);}
        boolean anySell=shown.sells>0;
        LinearLayout trendCard=integratedTrend(anySell?new RealizedTrend.Series(ct,cv):new RealizedTrend.Series(new long[0],new double[0]),
            (dailyYear?dailyMonth.getYear()+"년 월별 실현손익 누적":dailyMonth.getYear()+"년 "+dailyMonth.getMonthValue()+"월 일별 실현손익 누적")+" 추이",160);
        LinearLayout.LayoutParams trendLp=new LinearLayout.LayoutParams(-1,dp(160));
        trendLp.setMargins(0,dp(10),0,0);
        content.addView(trendCard,trendLp);
        addWeekdaySection();
        TextView note=text("한국시간 00:00~23:59 기준 · 매도가 원장에 기록되면 바로 반영 · 불러온 매도 체결 "+loaded+"건 기준"+
            (truncated?" · 마켓트렌드의 아주 오래된 체결 일부는 불러오지 않음":""),11);
        note.setTextColor(PremiumUi.MUTED);
        note.setPadding(dp(2),dp(8),0,dp(4));
        content.addView(note);
    }


    // ---- 1.5.9 (owner 2026-12-12): per weekday of the BUY - trades and return, stock and coin apart -----------------------
    private static java.util.List<java.util.Map<String,Object>> rowMaps(JSONArray rows){
        java.util.ArrayList<java.util.Map<String,Object>> out=new java.util.ArrayList<>();
        if(rows==null)return out;
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.optJSONObject(i);
            if(r==null)continue;
            java.util.HashMap<String,Object> m=new java.util.HashMap<>();
            java.util.Iterator<String> it=r.keys();
            while(it.hasNext()){
                String k=it.next();
                Object v=r.opt(k);
                if(v==null||v==JSONObject.NULL||v instanceof JSONObject||v instanceof JSONArray)continue;
                m.put(k,v);
            }
            out.add(m);
        }
        return out;
    }

    private void addWeekdaySection(){
        WeekdayProfitV1590.Bucket[] stock=WeekdayProfitV1590.empty(),coin=WeekdayProfitV1590.empty();
        for(String m:new String[]{"stock","coin"})
            for(String[] def:strategyList(m))
                if(inScope(dailyScope,dailyStrategy,m,def[0]))
                    WeekdayProfitV1590.add("stock".equals(m)?stock:coin,rowMaps(stats(m,def[0]).executions));
        TextView head=text("요일별 성과 · 매수일 기준",15);
        head.setTypeface(null,Typeface.BOLD);
        head.setPadding(dp(2),dp(14),0,dp(2));
        content.addView(head);
        TextView sub=text("월요일에 사서 수요일에 팔면 월요일로 집계 · 불러온 전체 기간 · 수익률 = 수익금 ÷ 판 수량의 매수금액",11);
        sub.setTextColor(PremiumUi.MUTED);
        sub.setPadding(dp(2),0,0,dp(4));
        content.addView(sub);
        if(!"coin".equals(dailyScope)){
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(6),0,0);
            content.addView(weekdayTable("주식",stock),lp);
        }
        if(!"stock".equals(dailyScope)){
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,dp(6),0,0);
            content.addView(weekdayTable("코인",coin),lp);
        }
    }

    private LinearLayout weekdayTable(String title,WeekdayProfitV1590.Bucket[] b){
        LinearLayout card=card();
        card.setPadding(dp(12),dp(8),dp(12),dp(8));
        TextView t=text(title,13);
        t.setTypeface(null,Typeface.BOLD);
        card.addView(t,new LinearLayout.LayoutParams(-1,dp(24)));
        card.addView(weekdayRow("요일","거래","수익금","수익률",true,Double.NaN));
        for(int i=0;i<7;i++)card.addView(weekdayRow(WeekdayProfitV1590.NAMES[i],b[i]));
        card.addView(weekdayRow("합계",WeekdayProfitV1590.total(b)));
        return card;
    }

    private LinearLayout weekdayRow(String name,WeekdayProfitV1590.Bucket b){
        if(b.trades==0)return weekdayRow(name,"-","-","-",false,Double.NaN);
        double rate=b.rate();
        return weekdayRow(name,b.trades+"건",WonFormat.signed(b.profit),
            Double.isNaN(rate)?"-":String.format(Locale.ROOT,"%+.2f%%",rate),false,b.profit);
    }

    private LinearLayout weekdayRow(String a,String b,String c,String d,boolean header,double tone){
        LinearLayout row=new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        String[] v={a,b,c,d};
        int[] w={6,8,18,12};
        for(int i=0;i<4;i++){
            TextView x=text(v[i],header?11:13);
            x.setGravity((i==0?Gravity.START:Gravity.END)|Gravity.CENTER_VERTICAL);
            x.setSingleLine(true);
            if(header)x.setTextColor(PremiumUi.MUTED);
            else if(i>=2&&!Double.isNaN(tone))paintProfit(x,tone);
            row.addView(x,new LinearLayout.LayoutParams(0,dp(header?20:25),w[i]));
        }
        return row;
    }

    private View profitCell(String caption,DailyProfitV0990.Day d,boolean current,int heightPx){
        LinearLayout cell=new LinearLayout(this);
        cell.setOrientation(LinearLayout.VERTICAL);
        cell.setGravity(Gravity.CENTER);
        cell.setPadding(dp(1),dp(2),dp(1),dp(2));
        int tone=d==null?PremiumUi.MUTED:d.sum>0?PremiumUi.PROFIT:d.sum<0?PremiumUi.LOSS:PremiumUi.MUTED;
        cell.setBackground(bg(d==null?Color.TRANSPARENT:ChartStyle.withAlpha(tone,30),
            current?accent():d==null?PremiumUi.LINE:ChartStyle.withAlpha(tone,90),8));
        TextView name=text(caption,12);
        name.setGravity(Gravity.CENTER);
        name.setTextColor(d==null?PremiumUi.MUTED:PremiumUi.TEXT);
        cell.addView(name,new LinearLayout.LayoutParams(-1,-2));
        TextView amount=text(d==null?"":DailyProfitV0990.compact(d.sum),12);
        amount.setGravity(Gravity.CENTER);
        amount.setTextColor(tone);
        amount.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        autoSingle(amount,8,12);
        cell.addView(amount,new LinearLayout.LayoutParams(-1,-2));
        cell.setContentDescription(caption+(d==null?" · 매도 없음":" · 확정 "+WonFormat.signed(d.sum)+" · 매도 "+d.sells+"건"));
        PremiumUi.tapMotion(cell);
        return cell;
    }

    private void renderAnalysisTab(){
        TextView title=text("분석 · 무엇을 바꾸면 손익이 나아지나",19);
        title.setTypeface(null,Typeface.BOLD);
        content.addView(title,new LinearLayout.LayoutParams(-1,dp(30)));
        LinearLayout.LayoutParams chipLp=new LinearLayout.LayoutParams(-1,dp(34));
        chipLp.setMargins(0,dp(3),0,0);
        content.addView(chipRow(scopeChips(),analysisScope,k->{analysisScope=k;analysisStrategy="all";render();}),chipLp);
        if(!"all".equals(analysisScope)){
            LinearLayout.LayoutParams sLp=new LinearLayout.LayoutParams(-1,dp(32));
            sLp.setMargins(0,dp(5),0,0);
            content.addView(strategyChips(analysisScope,analysisStrategy,k->{analysisStrategy=k;render();}),sLp);
        }
        if("all".equals(analysisScope)||"coin".equals(analysisScope))renderShadowShort();
        java.util.ArrayList<AnalysisV0990.Trade> all=new java.util.ArrayList<>();
        java.util.ArrayList<String> labels=new java.util.ArrayList<>();
        java.util.ArrayList<java.util.List<AnalysisV0990.Trade>> perTrades=new java.util.ArrayList<>();
        java.util.ArrayList<String[]> perScope=new java.util.ArrayList<>();
        for(String m:new String[]{"stock","coin"})
            for(String[] def:strategyList(m)){
                if(!inScope(analysisScope,analysisStrategy,m,def[0]))continue;
                perScope.add(new String[]{m,def[0]});
                java.util.List<AnalysisV0990.Trade> one=AnalysisV0990.trades(stats(m,def[0]).executions);
                all.addAll(one);
                labels.add(scopeTitle(m,def[0]));
                perTrades.add(one);
            }
        AnalysisV0990.Result total=AnalysisV0990.analyse(all);
        double sumAll=0;for(AnalysisV0990.Trade t:all)sumAll+=t.pnl;
        LinearLayout head=card();
        head.setPadding(dp(12),dp(7),dp(12),dp(7));
        TextView headline=text(total.trades==0?"끝난 거래 없음":"끝난 거래 "+total.trades+"건 · 승률 "+pct(total.winRate)+" · 손익 "+WonFormat.signed(Math.round(sumAll)),16);
        headline.setTypeface(null,Typeface.BOLD);
        autoSingle(headline,12,16);
        head.addView(headline,new LinearLayout.LayoutParams(-1,dp(26)));
        TextView facts=text("아래 금액은 \"그 변경이 과거에 있었다면 같은 거래의 손익이 얼마 달라졌나\"입니다. 같은 자료에서 찾은 규칙이라 앞으로는 이보다 작을 수 있고, 건수가 적으면 제안하지 않습니다.",11);
        facts.setTextColor(PremiumUi.MUTED);
        head.addView(facts,new LinearLayout.LayoutParams(-1,-2));
        content.addView(head,new LinearLayout.LayoutParams(-1,-2));

        for(int i=0;i<labels.size();i++){
            java.util.List<AnalysisV0990.Trade> one=perTrades.get(i);
            double sum=0;int wins=0;for(AnalysisV0990.Trade t:one){sum+=t.pnl;if(t.win())wins++;}
            LinearLayout box=card();
            box.setPadding(dp(11),dp(6),dp(11),dp(6));
            TextView name=text(labels.get(i)+" · "+(one.isEmpty()?"거래 없음":one.size()+"건 · 승률 "+pct(wins*100.0/one.size())+" · 손익 "+WonFormat.signed(Math.round(sum))),14);
            name.setTypeface(null,Typeface.BOLD);
            autoSingle(name,11,14);
            box.addView(name,new LinearLayout.LayoutParams(-1,dp(24)));
            java.util.List<AnalysisV0990.Suggestion> list=AnalysisV0990.suggestions(one);
            if(list.isEmpty()){
                TextView none=text(one.size()<AnalysisV0990.MIN_N*2?"거래가 "+(AnalysisV0990.MIN_N*2)+"건 미만이라 세팅 변경을 제안할 수 없음":"세팅을 바꿀 만큼 뚜렷하고 일관된 근거가 없음",12);
                none.setTextColor(PremiumUi.MUTED);
                box.addView(none);
            }
            for(AnalysisV0990.Suggestion g:list){
                String what,how;
                if("FRAME".equals(g.kind)){
                    String keepMarket=market;market=perScope.get(i)[0];
                    boolean already=strategyStopped(perScope.get(i)[1],g.bucket);
                    market=keepMarket;
                    what=tfLabel(g.bucket)+(already?" 매수 정지 (이미 정지됨 · 유지)":" 매수 정지");
                    how=already?"이미 정지한 시간봉입니다. 다시 켜지 말 것":"전략 화면에서 이 시간봉 정지";
                }else if("HOUR".equals(g.kind)){
                    what=g.bucket+" 신규매수 제한";
                    how="앱에 시간대 제한 기능이 아직 없음(만들어야 함)";
                }else if("WEEKDAY".equals(g.kind)){
                    what=g.bucket+"요일 신규매수 제한";
                    how="앱에 요일 제한 기능이 아직 없음(만들어야 함)";
                }else if("SCORE".equals(g.kind)){
                    what="매수 시점 시장점수 "+g.bucket+" 구간 신규매수 제한";
                    how="앱에 시장점수 구간 제한 기능이 아직 없음(만들어야 함) · 점수는 매수 순간의 값입니다";
                }else if("BTC".equals(g.kind)){
                    what=g.bucket+" 코인 신규매수 제한";
                    how="앱에 BTC 연동 제한 기능이 아직 없음(만들어야 함)";
                }else{
                    what="손절을 "+g.bucket+"에 설정";
                    how="상한 추정: 중간에 -3%를 찍고 이익으로 끝난 거래는 체결 기록에 없어 실제 효과는 더 작을 수 있음";
                }
                TextView line=text("▶ "+what+"  →  과거 손익 "+WonFormat.signed(g.gain),13);
                line.setTypeface(null,Typeface.BOLD);
                line.setTextColor(g.consistent||"STOP".equals(g.kind)?PremiumUi.PROFIT:PremiumUi.TEXT);
                line.setPadding(0,dp(4),0,0);
                box.addView(line);
                String why=("STOP".equals(g.kind)?"-3% 이하로 끝난 ":"해당 ")+g.n+"건 합계 "+WonFormat.signed(g.pnlOfThose)+
                    ("STOP".equals(g.kind)?"":" (승률 "+pct(g.winRate)+")")+
                    ("STOP".equals(g.kind)?"":g.consistent?" · 전반·후반 모두 손실":" · 전반·후반 중 한쪽은 손실 아님(참고만)");
                TextView detail=text(why+"\n"+how,11);
                detail.setTextColor(PremiumUi.MUTED);
                box.addView(detail);
            }
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.setMargins(0,dp(6),0,0);
            content.addView(box,lp);
        }
        analysisTable("근거 · 매수 시간대별 (한국시간)",total.byHour);
        analysisTable("근거 · 시간봉별",total.byFrame);
        analysisTable("근거 · 매수 시점 시장점수 구간별 (매수 순간의 점수 기준)",total.byBuyScore);
        analysisTable("근거 · BTC 연동별 (코인)",total.byBtc);
        String cover="시장점수 기록: 매수 시점 "+total.withBuyScore+"/"+total.trades+"건 · 매도 시점 "+total.withSellScore+"건"
            +(Double.isNaN(total.avgSellScoreMinusBuy)?"":" · 매수→매도 평균 점수 변화 "+String.format(Locale.KOREA,"%+.1f",total.avgSellScoreMinusBuy))
            +" · 기록이 없는 거래(점수 기록 1시간 이상 공백·장외)는 이 표에서 빠집니다. BTC 연동은 0.10.0 이후 기록된 코인만 들어갑니다.";
        TextView limit=text(cover,11);
        limit.setTextColor(PremiumUi.MUTED);
        limit.setPadding(dp(2),dp(8),0,dp(4));
        content.addView(limit);
    }

    // ---- 1.0.8 (#232): virtual short of the coin reference-bar / MA signals on the Bybit top-50 (read-only block of the analysis tab) ----------

    private String shadowPct(double v){return Double.isNaN(v)?"—":String.format(Locale.KOREA,"%+.2f%%",v);}
    private int shadowColor(double v){return Double.isNaN(v)?PremiumUi.MUTED:v>0.005?PremiumUi.PROFIT:v<-0.005?PremiumUi.LOSS:PremiumUi.TEXT;}

    private TextView shadowChip(String label,int color){
        TextView chip=text(label,12);
        chip.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        chip.setTextColor(color);
        chip.setGravity(Gravity.CENTER);
        chip.setSingleLine(true);
        chip.setPadding(dp(9),dp(3),dp(9),dp(3));
        chip.setBackground(bg((color&0x00FFFFFF)|0x2A000000,(color&0x00FFFFFF)|0x66000000,11));
        return chip;
    }

    private TextView shadowCell(String value,int color,boolean bold,float weight,int gravity){
        TextView t=text(value,12);
        t.setTextColor(color);
        t.setGravity(gravity|Gravity.CENTER_VERTICAL);
        t.setSingleLine(true);
        if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        autoSingle(t,10,13);
        t.setLayoutParams(new LinearLayout.LayoutParams(0,dp(26),weight));
        return t;
    }

    private LinearLayout shadowTile(String title,ShadowShortSummary.Leg leg,boolean best){
        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setGravity(Gravity.CENTER_HORIZONTAL);
        tile.setPadding(dp(5),dp(9),dp(5),dp(9));
        tile.setBackground(bg(Color.rgb(16,22,31),best?PremiumUi.PROFIT:Color.rgb(36,48,64),12));
        TextView key=text(title,12);
        key.setTextColor(PremiumUi.MUTED);
        key.setGravity(Gravity.CENTER);
        key.setSingleLine(true);
        autoSingle(key,10,12);
        tile.addView(key,new LinearLayout.LayoutParams(-1,dp(20)));
        TextView value=text(leg.n>0?shadowPct(leg.avg):"—",20);
        value.setTypeface(null,Typeface.BOLD);
        value.setGravity(Gravity.CENTER);
        value.setTextColor(shadowColor(leg.avg));
        autoSingle(value,13,20);
        tile.addView(value,new LinearLayout.LayoutParams(-1,dp(32)));
        TextView sub=text(leg.n>0?"승률 "+Math.round(leg.winRate)+"% · "+leg.n+"건":"거래 없음",12);
        sub.setTextColor(PremiumUi.MUTED);
        sub.setGravity(Gravity.CENTER);
        sub.setSingleLine(true);
        autoSingle(sub,9,12);
        tile.addView(sub,new LinearLayout.LayoutParams(-1,dp(20)));
        return tile;
    }

    private void shadowKindRow(LinearLayout box,String name,ShadowShortSummary s,String kind){
        int cols=ShadowShortSummary.LEGS.length;
        ShadowShortSummary.Leg[] legs=new ShadowShortSummary.Leg[cols];
        int n=0;
        for(int i=0;i<cols;i++){legs[i]=s.kind(kind,ShadowShortSummary.LEGS[i]);n=Math.max(n,legs[i].n);}
        LinearLayout row=new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.addView(shadowCell(name+(n>0?"  "+n+"건":""),PremiumUi.TEXT,true,1.5f,Gravity.LEFT));
        for(int i=0;i<cols;i++)row.addView(shadowCell(legs[i].n>0?shadowPct(legs[i].avg):"—",shadowColor(legs[i].avg),true,1f,Gravity.RIGHT));
        box.addView(row);
    }

    private TextView shadowGroupTitle(String title,String caption,LinearLayout box,int topDp){
        TextView h=text(title,13);
        h.setTypeface(null,Typeface.BOLD);
        h.setPadding(dp(2),dp(topDp),0,0);
        box.addView(h);
        TextView c=text(caption,12);
        c.setTextColor(PremiumUi.MUTED);
        c.setPadding(dp(2),dp(1),0,dp(5));
        box.addView(c);
        return h;
    }

    private void shadowTileRow(LinearLayout box,ShadowShortSummary s,int from,int to){
        int best=s.bestLeg(from,to);
        LinearLayout tiles=new LinearLayout(this);
        for(int i=from;i<to;i++){
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1f);
            if(i>from)lp.setMargins(dp(6),0,0,0);
            tiles.addView(shadowTile(ShadowShortSummary.TITLES[i],s.all(ShadowShortSummary.LEGS[i]),i==best),lp);
        }
        box.addView(tiles,new LinearLayout.LayoutParams(-1,-2));
    }

    // ---- 1.1.5 (#239) / 1.1.7 (#242): 기준봉(S) / MA(S) ------------------------------------------------------------------------------------------------
    private boolean isShortRow(JSONObject p){return p!=null&&p.has("rule")&&p.has("leg_side");}

    /** How old the shown Bybit price is ("3초 전"); "대기" before the first refresh of a new position. */
    private String priceAge(long markAtMs){
        if(markAtMs<=0)return "대기";
        long sec=Math.max(0L,(System.currentTimeMillis()-markAtMs)/1000L);
        if(sec<60)return sec+"초 전";
        if(sec<3600)return (sec/60)+"분 전";
        return (sec/3600)+"시간 전";
    }

    /** A Bybit price is in USDT, never in won: plain number with as many decimals as the size needs. */
    private String usdt(double v){
        if(!finite(v)||v<=0)return "—";
        String f=v>=1000?"%,.2f":v>=1?"%,.4f":"%.6f";
        return String.format(Locale.US,f,v);
    }

    private final java.util.Map<String,java.util.Map<String,Float>> shortBoardMemory=new java.util.HashMap<>();
    private final java.util.Map<String,String> shortBoardSel=new java.util.HashMap<>();
    private String shortBoardKey="";

    /** The compact board of a virtual-short strategy (one row per rule, tap for time frames / curve / trades). Replaces the generic frame cards for these two tabs. */
    private void renderShortBoard(){
        final String scope=strategy;
        JSONObject l=ledger(market,scope);
        final java.io.File offFlag=new java.io.File(new java.io.File(new java.io.File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070"),"coin"),"short_shadow_v108_off");
        final String boardKind=ShortControl.kindOf(scope);
        boolean paused=offFlag.exists()||ShortControl.paused(ShortControl.read(this),boardKind);
        ShadowShortSummary link=ShadowShortSummary.read(new java.io.File(new java.io.File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070"),"coin/short_shadow_v108_summary.json"));
        String state=link==null?"NONE":link.linkState(System.currentTimeMillis());
        java.util.Map<String,Float> memory=shortBoardMemory.get(scope);
        if(memory==null){memory=new java.util.HashMap<>();shortBoardMemory.put(scope,memory);}
        String visit=market+"/"+scope+"/"+page;
        if(!visit.equals(shortBoardKey)){memory.remove("entered");shortBoardKey=visit;}
        String sel=shortBoardSel.get(scope);
        String rule=sel==null?"":sel.contains("|")?sel.substring(0,sel.indexOf('|')):sel;
        String frame=sel==null||!sel.contains("|")?"all":sel.substring(sel.indexOf('|')+1);
        ShortBoardUi board=new ShortBoardUi(this,l,strategyName(market,scope),rule,frame,paused,state,memory,new ShortBoardUi.Host(){
            @Override public void remember(String r,String f){shortBoardSel.put(scope,r+"|"+f);}
            @Override public void togglePause(){
                try{
                    if(offFlag.exists())offFlag.delete();                                     // the legacy whole-loop flag of 1.0.8 is cleared as well
                    boolean now=ShortControl.paused(ShortControl.read(UnifiedVisualActivity.this),boardKind);
                    ShortControl.setPaused(UnifiedVisualActivity.this,boardKind,null,!now);
                }catch(Throwable ignored){}
                render();
            }
        });
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(dp(2),dp(4),dp(2),dp(8));
        content.addView(board.view(),lp);
    }

    private void renderShadowShort(){
        ShadowShortSummary s=ShadowShortSummary.read(new java.io.File(new java.io.File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070"),"coin/short_shadow_v108_summary.json"));
        LinearLayout box=card();
        box.setPadding(dp(13),dp(11),dp(13),dp(12));
        LinearLayout head=new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout titles=new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView title=text("가상 숏 · Bybit 상위 50",16);
        title.setTypeface(null,Typeface.BOLD);
        title.setSingleLine(true);
        autoSingle(title,13,16);
        titles.addView(title,new LinearLayout.LayoutParams(-1,dp(24)));
        TextView subtitle=text("코인 기준봉·MA 신호를 롱·숏 6가지 규칙으로 같이 가상 매매 · 주문 없음",12);
        subtitle.setTextColor(PremiumUi.MUTED);
        subtitle.setSingleLine(true);
        autoSingle(subtitle,9,12);
        titles.addView(subtitle,new LinearLayout.LayoutParams(-1,dp(18)));
        head.addView(titles,new LinearLayout.LayoutParams(0,-2,1f));
        String link=s==null?"NONE":s.linkState(System.currentTimeMillis());
        head.addView(shadowChip("OK".equals(link)?"● 연결 정상":"STALE".equals(link)?"● 응답 없음":"● 대기 중",
            "OK".equals(link)?PremiumUi.PROFIT:"STALE".equals(link)?PremiumUi.LOSS:PremiumUi.MUTED),new LinearLayout.LayoutParams(-2,dp(26)));
        box.addView(head,new LinearLayout.LayoutParams(-1,-2));

        if(s==null||s.exits==0){
            LinearLayout empty=new LinearLayout(this);
            empty.setOrientation(LinearLayout.VERTICAL);
            empty.setGravity(Gravity.CENTER);
            empty.setPadding(dp(8),dp(16),dp(8),dp(14));
            empty.setBackground(bg(Color.rgb(16,22,31),Color.rgb(36,48,64),12));
            TextView t1=text(s==null?"아직 기록이 없습니다":"아직 끝난 거래가 없습니다",15);
            t1.setTypeface(null,Typeface.BOLD);
            t1.setGravity(Gravity.CENTER);
            empty.addView(t1,new LinearLayout.LayoutParams(-1,dp(26)));
            TextView t2=text(s==null?"앱이 Bybit에 연결되면 이곳에 롱·숏 성적이 쌓입니다."
                :"감시 "+s.universe+"종목 · 신호 "+s.signals+"건 · 체결 "+s.fills+"건 · 대기 "+s.pending+"건 · 진행 "+s.open+"건",12);
            t2.setTextColor(PremiumUi.MUTED);
            t2.setGravity(Gravity.CENTER);
            empty.addView(t2,new LinearLayout.LayoutParams(-1,-2));
            if(s!=null&&"STALE".equals(link)&&!s.lastError.isEmpty()){
                TextView t3=text("마지막 오류: "+s.lastError,12);
                t3.setTextColor(PremiumUi.LOSS);
                t3.setGravity(Gravity.CENTER);
                empty.addView(t3,new LinearLayout.LayoutParams(-1,-2));
            }
            LinearLayout.LayoutParams elp=new LinearLayout.LayoutParams(-1,-2);
            elp.setMargins(0,dp(9),0,0);
            box.addView(empty,elp);
        }else{
            shadowGroupTitle("① 전매 · 목표 또는 손절에 닿으면 전량 청산","기존(숏) = 롱과 같은 폭, 방향만 반대 · 거울(숏) = 롱의 목표 폭과 손절 폭을 서로 바꿈",box,9);
            shadowTileRow(box,s,0,3);
            shadowGroupTitle("② 분할 · 롱의 실제 청산 과정 (분할매도·보호선·고점추적)","기존(숏) = 내릴 때 분할 익절, 오르면 전량 손절 · 거울(숏) = 오를 때 나눠 손절, 내리면 전량 익절",box,12);
            shadowTileRow(box,s,3,6);
            int n=0;
            for(String legName:ShadowShortSummary.LEGS)n=Math.max(n,s.all(legName).n);
            if(n<ShadowShortSummary.MIN_SAMPLE){
                TextView few=text("표본 "+n+"건 · "+ShadowShortSummary.MIN_SAMPLE+"건이 쌓이기 전에는 참고만 하세요",12);
                few.setTextColor(PremiumUi.WAIT);
                few.setPadding(dp(2),dp(7),0,0);
                box.addView(few);
            }
            TextView by=text("전략별 평균 수익률",12);
            by.setTextColor(PremiumUi.MUTED);
            by.setPadding(dp(2),dp(11),0,dp(2));
            box.addView(by);
            LinearLayout cols=new LinearLayout(this);
            cols.addView(shadowCell("",PremiumUi.MUTED,false,1.5f,Gravity.LEFT));
            for(int i=0;i<ShadowShortSummary.LEGS.length;i++)cols.addView(shadowCell(ShadowShortSummary.SHORT_TITLES[i],PremiumUi.MUTED,false,1f,Gravity.RIGHT));
            box.addView(cols);
            shadowKindRow(box,"기준봉",s,"reference");
            shadowKindRow(box,"MA",s,"ma");
            TextView counts=text("체결 "+s.fills+"건 · 미체결 만료 "+s.expired+"건 · 대기 "+s.pending+"건 · 진행 "+s.open+"건",12);
            counts.setTextColor(PremiumUi.MUTED);
            counts.setPadding(dp(2),dp(8),0,0);
            box.addView(counts);
            if(!s.recent.isEmpty()){
                TextView rh=text("최근 끝난 거래 · 분할(롱) / 분할 기존(숏) / 분할 거울(숏)",12);
                rh.setTextColor(PremiumUi.MUTED);
                rh.setPadding(dp(2),dp(11),0,dp(2));
                box.addView(rh);
                int[] shown={3,4,5};
                for(ShadowShortSummary.Recent r:s.recent){
                    LinearLayout row=new LinearLayout(this);
                    row.setGravity(Gravity.CENTER_VERTICAL);
                    String coin=r.symbol.endsWith("USDT")?r.symbol.substring(0,r.symbol.length()-4):r.symbol;
                    row.addView(shadowCell(coin+" · "+("ma".equals(r.kind)?"MA":"기준봉")+" "+r.frame,PremiumUi.TEXT,false,1.5f,Gravity.LEFT));
                    for(int k:shown)row.addView(shadowCell(shadowPct(r.net[k]),shadowColor(r.net[k]),false,1f,Gravity.RIGHT));
                    box.addView(row);
                }
            }
            int amb=s.ambiguousTotal();
            String note="수수료·펀딩비·호가차 반영, 실주문 아님. 1분봉으로 판단하며 같은 1분에 두 선을 다 건드린 "+amb+"건은 손절이 먼저 난 것으로 계산했습니다. 하락장 구간의 결과일 수 있습니다.";
            TextView foot=text(note,12);
            foot.setTextColor(PremiumUi.MUTED);
            foot.setPadding(dp(2),dp(9),0,0);
            box.addView(foot);
        }
        LinearLayout.LayoutParams blp=new LinearLayout.LayoutParams(-1,-2);
        blp.setMargins(0,dp(8),0,dp(2));
        content.addView(box,blp);
    }

    private String holdText(double minutes){
        if(minutes>=1440)return String.format(Locale.KOREA,"%.1f일",minutes/1440.0);
        if(minutes>=60)return String.format(Locale.KOREA,"%.1f시간",minutes/60.0);
        return String.format(Locale.KOREA,"%.0f분",minutes);
    }

    private void analysisTable(String heading,java.util.Map<String,AnalysisV0990.Bucket> buckets){
        boolean any=false;
        for(AnalysisV0990.Bucket b:buckets.values())if(b.n>0)any=true;
        if(!any)return;
        TextView h=text(heading,14);
        h.setTypeface(null,Typeface.BOLD);
        h.setPadding(dp(2),dp(10),0,dp(3));
        content.addView(h);
        LinearLayout box=card();
        box.setPadding(dp(10),dp(4),dp(10),dp(4));
        for(AnalysisV0990.Bucket b:buckets.values()){
            if(b.n==0)continue;
            LinearLayout line=new LinearLayout(this);
            line.setGravity(Gravity.CENTER_VERTICAL);
            TextView name=text(b.label,12);
            line.addView(name,new LinearLayout.LayoutParams(0,dp(24),1.1f));
            TextView n=text(b.n+"건",12);
            n.setTextColor(PremiumUi.MUTED);
            n.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            line.addView(n,new LinearLayout.LayoutParams(0,dp(24),.8f));
            TextView win=text("승률 "+pct(b.winRate()),12);
            win.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            win.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
            line.addView(win,new LinearLayout.LayoutParams(0,dp(24),1.3f));
            TextView avg=text(Double.isNaN(b.avgPct())?"—":String.format(Locale.KOREA,"%+.2f%%",b.avgPct()),12);
            avg.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            if(!Double.isNaN(b.avgPct()))avg.setTextColor(b.avgPct()>0?PremiumUi.PROFIT:b.avgPct()<0?PremiumUi.LOSS:PremiumUi.MUTED);
            line.addView(avg,new LinearLayout.LayoutParams(0,dp(24),1.2f));
            TextView big=text(b.bigLosses>0?"-3%↓ "+b.bigLosses:"",12);
            big.setTextColor(PremiumUi.LOSS);
            big.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            line.addView(big,new LinearLayout.LayoutParams(0,dp(24),1f));
            box.addView(line);
        }
        content.addView(box,new LinearLayout.LayoutParams(-1,-2));
    }

    private final java.util.Map<String,Float> integratedBoardMemory=new java.util.HashMap<>();
    private String integratedBoardKey="";

    /** 1.1.8 (#243): the integrated dashboard per strategy in three groups (stock / coin Upbit / coin virtual short Bybit), see IntegratedBoardUi. */
    /** 1.7.4 (owner 2026-12-13): the savings of 스와핑 (20 % of a positive month profit is set aside, a loss month is made good from it). NaN = no 스와핑 record yet. */
    private double swapVault(JSONObject snapshot){
        try{
            JSONObject led=ledger(snapshot,"coin","swap");
            JSONObject sw=led==null?null:led.optJSONObject("swap");
            if(sw==null||!sw.has("withdrawn")||sw.isNull("withdrawn"))return Double.NaN;
            double v=sw.optDouble("withdrawn",Double.NaN);
            return finite(v)?v:Double.NaN;
        }catch(Exception e){return Double.NaN;}
    }

    private void renderIntegratedHome(){
        double realized=0,unrealized=0;
        final double vault=swapVault(copyCache());
        int knownR=0,knownU=0,totalScopes=0;
        boolean anyError=false;
        for(String m:new String[]{"stock","coin"}){
            for(String[] def:dashboardList(m)){                            // 1.4.2 (owner): the coin shorts are not on the dashboard at all
                Stats v=stats(m,def[0]);
                totalScopes++;
                if(finite(v.realized)){realized+=v.realized;knownR++;}
                if(finite(v.unrealized)){unrealized+=v.unrealized;knownU++;}
                if(v.sourceError)anyError=true;
            }
        }
        boolean complete=knownR==totalScopes&&knownU==totalScopes;
        java.util.ArrayList<IntegratedBoardUi.Group> groups=new java.util.ArrayList<>();
        String[] titles={"주식","코인 · 업비트"};
        int[] accents={Color.rgb(112,166,255),Color.rgb(74,222,160)};
        for(int g=0;g<2;g++){
            IntegratedBoardUi.Group group=new IntegratedBoardUi.Group();
            group.title=titles[g];
            group.accent=accents[g];
            String m=g==0?"stock":"coin";
            for(String[] def:dashboardList(m)){
                Stats v=stats(m,def[0]);
                IntegratedBoardUi.Tile tile=new IntegratedBoardUi.Tile();
                tile.market=m;tile.strategy=def[0];tile.title=def[1];
                tile.total=v.total;tile.realized=v.realized;tile.unrealized=v.unrealized;tile.win=v.win;
                tile.closed=v.flowSold;tile.held=v.positions.length();tile.error=v.sourceError;
                if("coin".equals(m)&&"swap".equals(def[0])&&finite(vault)){tile.vault=vault;if(finite(tile.realized))tile.realized-=vault;}   // 1.7.4: 확정 excludes what sits in the 금고
                group.tiles.add(tile);
            }
            groups.add(group);
        }
        String visit="integrated/"+page;
        if(!visit.equals(integratedBoardKey)){integratedBoardMemory.remove("entered");integratedBoardKey=visit;}
        LinearLayout allGraph=integratedTrend(uiSnapshot.trends.get("integrated/all"),
            "전 전략 실현손익 추세 · 주식 + 코인 합산",104);
        IntegratedBoardUi board=new IntegratedBoardUi(this,realized+unrealized,knownR>0?(finite(vault)?realized-vault:realized):Double.NaN,knownU>0?unrealized:Double.NaN,vault,
            complete,anyError?"원장 조회 오류":"원장 확인 중",groups,integratedBoardMemory,new IntegratedBoardUi.Host(){
                @Override public void open(String m,String s){
                    integratedMode=false;market=m;strategy=s;
                    page="home";resetHistoryFilter();persistNavigation();showShell();
                }
                @Override public boolean folded(String groupKey){return isGroupCollapsed("home/"+groupKey);}
                @Override public void fold(String groupKey,boolean folded){
                    setGroupsCollapsed(java.util.Collections.singletonList("home/"+groupKey),folded);
                }
            },allGraph);                                                     // 1.4.2 (owner): the line chart is directly under the result card
        content.addView(board.view(),new LinearLayout.LayoutParams(-1,-2));
    }
    // ---- collapsible sections (dashboard markets, holdings strategies) -----------------------------------------
    private java.util.HashSet<String> collapsedGroups;
    private boolean isGroupCollapsed(String key){
        if(collapsedGroups==null){
            collapsedGroups=new java.util.HashSet<>();
            try{
                java.util.Set<String> saved=getSharedPreferences("artitrade_ui_navigation_v1",MODE_PRIVATE)
                    .getStringSet("collapsed_groups_v1",null);
                if(saved!=null)collapsedGroups.addAll(saved);
            }catch(Exception ignored){}
        }
        return collapsedGroups.contains(key);
    }
    private void setGroupsCollapsed(java.util.Collection<String> keys,boolean collapsed){
        isGroupCollapsed("");   // make sure the saved state is loaded
        for(String key:keys){if(collapsed)collapsedGroups.add(key);else collapsedGroups.remove(key);}
        try{
            getSharedPreferences("artitrade_ui_navigation_v1",MODE_PRIVATE).edit()
                .putStringSet("collapsed_groups_v1",new java.util.HashSet<>(collapsedGroups)).apply();
        }catch(Exception ignored){}
        render();
    }
    /** Folded / open must be unmistakable: a labelled pill (접기 = filled, 펼치기 = outlined) plus a container that
     *  gets an accent border when open and a plain dim one when folded. */
    private TextView foldPill(boolean folded,int accent){
        TextView t=text(folded?"펼치기  ▾":"접기  ▴",12);
        t.setTypeface(null,Typeface.BOLD);
        t.setGravity(Gravity.CENTER);
        t.setSingleLine(true);
        t.setPadding(dp(11),dp(4),dp(11),dp(4));
        if(folded){
            t.setTextColor(Color.rgb(176,190,208));
            t.setBackground(bg(Color.rgb(12,16,22),ChartStyle.withAlpha(accent,150),14));
        }else{
            t.setTextColor(Color.rgb(8,12,18));
            t.setBackground(bg(accent,0,14));
        }
        return t;
    }
    private void foldContainerStyle(View box,boolean folded,int accent){
        if(folded)box.setBackground(bg(Color.rgb(11,15,21),PremiumUi.LINE,13));
        else box.setBackground(bg(PremiumUi.SURFACE,ChartStyle.withAlpha(accent,190),13));
    }
    /**
     * Section header that folds its content. The 확정/보유 profit bars stay visible while it is folded, so a
     * folded section still shows how much it has made or lost.
     */
    private LinearLayout collapsibleHeader(final String key,String title,String sub,boolean collapsed,
                                            double realized,double holding,double scale,int accent){
        LinearLayout box=card();
        box.setPadding(dp(11),dp(8),dp(11),dp(6));
        foldContainerStyle(box,collapsed,accent);
        LinearLayout row=new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        View bar=new View(this);
        bar.setBackground(bg(accent,0,2));
        LinearLayout.LayoutParams barLp=new LinearLayout.LayoutParams(dp(4),dp(22));
        barLp.setMargins(0,0,dp(8),0);
        row.addView(bar,barLp);
        TextView t=text(title,16);
        t.setTypeface(null,Typeface.BOLD);
        t.setSingleLine(true);
        row.addView(t,new LinearLayout.LayoutParams(0,dp(30),1));
        TextView hint=text(sub,11);
        hint.setTextColor(PremiumUi.MUTED);
        hint.setSingleLine(true);
        LinearLayout.LayoutParams hintLp=new LinearLayout.LayoutParams(-2,dp(30));
        hintLp.setMargins(0,0,dp(8),0);
        row.addView(hint,hintLp);
        row.addView(foldPill(collapsed,accent),new LinearLayout.LayoutParams(-2,dp(30)));
        box.addView(row);
        PnlSplitView split=new PnlSplitView(this);
        split.set(realized,holding,scale);
        LinearLayout.LayoutParams sl=new LinearLayout.LayoutParams(-1,dp(PnlSplitView.HEIGHT_DP));
        sl.setMargins(0,dp(2),0,0);
        box.addView(split,sl);
        box.setContentDescription(title+(collapsed?" · 접힘":" · 펼침")+" · 탭하면 "+(collapsed?"펼치기":"접기"));
        box.setOnClickListener(v->setGroupsCollapsed(java.util.Collections.singletonList(key),!collapsed));
        PremiumUi.tapMotion(box);
        return box;
    }
    /** Small coloured dot instead of a footnote: green = live exchange tick, amber = last/stale, grey = unknown. */
    private void setQuoteDot(TextView dot,int color,String description){
        dot.setText("●");
        dot.setTextColor(color);
        dot.setContentDescription(description);
    }
    private TextView quoteDot(){
        TextView dot=new TextView(this);
        dot.setText("●");
        dot.setTextSize(10);
        dot.setTextColor(Color.rgb(120,132,150));
        dot.setIncludeFontPadding(false);
        dot.setGravity(Gravity.CENTER);
        dot.setContentDescription("시세 상태 확인 중");
        return dot;
    }
    private TextView holdingStat(LinearLayout parent,String key,String value,int color,float weight){
        return holdingStat(parent,key,value,color,weight,null);
    }
    private TextView holdingStat(LinearLayout parent,String key,String value,int color,float weight,TextView dot){
        LinearLayout col=new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        LinearLayout keyRow=new LinearLayout(this);
        keyRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView k=text(key,11);
        k.setTextColor(PremiumUi.MUTED);
        k.setSingleLine(true);
        keyRow.addView(k);
        if(dot!=null){
            LinearLayout.LayoutParams dlp=new LinearLayout.LayoutParams(dp(14),dp(14));
            dlp.setMargins(dp(3),0,0,0);
            keyRow.addView(dot,dlp);
        }
        col.addView(keyRow);
        TextView v=text(value,14);
        v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        v.setTextColor(color);
        v.setPadding(0,dp(1),dp(4),0);
        autoSingle(v,12,14);
        col.addView(v,new LinearLayout.LayoutParams(-1,dp(22)));
        parent.addView(col,new LinearLayout.LayoutParams(0,-2,weight));
        return v;
    }
    /**
     * One holding as a visual card: strategy colour stripe, return pill, +-20% gauge and labelled
     * figures. Same card for the integrated page and every strategy page. Display only.
     */
    private LinearLayout buildHoldingCard(JSONObject p,String scopeMarket,String sourceStrategy,
                                          double pnl,double rate,int accent,boolean withActions){
        int tone=!finite(pnl)&&!finite(rate)?Color.rgb(177,188,202):
            (finite(pnl)?pnl:rate)>0?ChartStyle.UP:(finite(pnl)?pnl:rate)<0?ChartStyle.DOWN:PremiumUi.TEXT;
        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.HORIZONTAL);
        tile.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,13));
        View stripe=new View(this);
        stripe.setBackground(bg(accent,0,2));
        LinearLayout.LayoutParams stripeLp=new LinearLayout.LayoutParams(dp(4),-1);
        stripeLp.setMargins(dp(7),dp(9),0,dp(9));
        tile.addView(stripe,stripeLp);
        LinearLayout body=new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(10),dp(8),dp(10),dp(8));
        tile.addView(body,new LinearLayout.LayoutParams(0,-2,1));

        LinearLayout top=new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView frameBadge=tradeStage(holdingFrameBadge(p,sourceStrategy),
            Color.rgb(37,55,88),Color.rgb(154,199,255));
        top.addView(frameBadge,new LinearLayout.LayoutParams(dp(57),dp(28)));
        TextView symbol=text(nameOf(p)+btcTag(p)+(isTrendRow(p)?" · 트렌드":""),16);
        symbol.setTypeface(null,Typeface.BOLD);
        symbol.setSingleLine(true);
        symbol.setEllipsize(android.text.TextUtils.TruncateAt.END);
        bindSymbolFourTap(symbol,p,scopeMarket);
        LinearLayout.LayoutParams symbolLayout=new LinearLayout.LayoutParams(0,dp(28),1);
        symbolLayout.setMargins(dp(8),0,dp(6),0);
        top.addView(symbol,symbolLayout);
        TextView pill=text(finite(rate)?signedPct(rate):"—",16);
        pill.setTypeface(null,Typeface.BOLD);
        pill.setGravity(Gravity.CENTER);
        pill.setSingleLine(true);
        pill.setTextColor(tone);
        pill.setPadding(dp(10),0,dp(10),0);
        pill.setBackground(bg(ChartStyle.withAlpha(tone,34),ChartStyle.withAlpha(tone,90),12));
        top.addView(pill,new LinearLayout.LayoutParams(-2,dp(28)));
        body.addView(top);

        double qty=usefulNumber(p,"qty","quantity","holding_qty");
        double entry=positionBuyPrice(p);
        double current=positionMark(p);
        double paid=usefulNumber(p,"buy_amount","gmo_cost_basis");
        if(!finite(paid)&&finite(entry)&&entry>0&&finite(qty)&&qty>0)paid=entry*qty;

        // 1. Result first: evaluated profit (big) and the current price, then the +-20 % gauge.
        TextView dot=quoteDot();
        LinearLayout resultRow=new LinearLayout(this);
        resultRow.setPadding(0,dp(6),0,0);
        heroStat(resultRow,"평가손익",finite(pnl)?WonFormat.signed(pnl):"—",tone,1.35f,null);
        boolean virtualShort=isShortRow(p);                                   // 1.1.5: Bybit USDT prices, no broker order behind it
        String quoteLabel=isStockPosition(p)&&"LAST_LEDGER".equals(p.optString("stock_quote_status",""))?"저장가":"현재가";
        if(virtualShort)quoteLabel="현재가 · "+priceAge(p.optLong("mark_at",0L));
        TextView nowValue=heroStat(resultRow,quoteLabel,finite(current)&&current>0?(virtualShort?usdt(current)+" USDT":WonFormat.price(current)):"조회 중",tone,1f,dot);
        body.addView(resultRow);
        // 1.0.4 (owner 12-04): the +-20 % gauge is removed; its room now carries the exit prices and the reward / risk inside the price map below.

        if(!virtualShort){                                                    // 1.1.8: a virtual short has no stop / target price map (and its USDT prices are not won)
            // 2. Price map: stop - buy price - first profit target with the current price on it.
            double stopPrice=usefulNumber(p,"stop_loss_price");
            double firstTarget=firstProfitTargetValue(p,scopeMarket,sourceStrategy);
            double secondTarget=usefulNumber(p,"second_profit_target");
            int profitStage=(int)Math.round(p.optDouble("profit_stage",0d));
            // Once the first profit stage has been SOLD, the next target is the second one; showing the already
            // filled first target made a normal holding look like "target reached but not sold".
            boolean showSecond=profitStage==1&&finite(secondTarget)&&secondTarget>0;
            boolean allStagesSold=profitStage>=2;
            double targetPrice=showSecond?secondTarget:(allStagesSold?Double.NaN:firstTarget);
            double stopPct=p.optDouble("stop_loss_pct",Double.NaN);
            if(!finite(stopPct)&&finite(stopPrice)&&stopPrice>0&&finite(entry)&&entry>0)stopPct=(stopPrice/entry-1d)*100d;
            double targetPct=finite(targetPrice)&&targetPrice>0&&finite(entry)&&entry>0?(targetPrice/entry-1d)*100d:Double.NaN;
            PriceLadderView ladder=new PriceLadderView(this);
            ladder.set(stopPrice,entry,targetPrice,current);
            LinearLayout.LayoutParams ladderLp=new LinearLayout.LayoutParams(-1,dp(PriceLadderView.HEIGHT_DP));
            ladderLp.setMargins(0,dp(2),0,dp(6));
            body.addView(ladder,ladderLp);

            // 3. Exit prices, percentages, stage note and reward / risk are drawn INSIDE the price map (no overlap: one row each, see PriceLadderView).
            String exitNote="";
            if(finite(targetPrice)&&finite(stopPrice)&&finite(entry)&&stopPrice<entry&&targetPrice>entry)
                exitNote="손익비 1 : "+number(Math.round((targetPrice-entry)/(entry-stopPrice)*10d)/10d);
            String stageNote=profitStage==1?"1차 매도 완료":allStagesSold?"1·2차 매도 완료":"";
            boolean targetKnown=finite(targetPrice)&&targetPrice>0;
            String targetOpen=targetKnown?"":(allStagesSold?"고점 추적":firstProfitTargetText(p,sourceStrategy));
            ladder.setNotes("미확인",targetOpen,stageNote,exitNote);
        }

        LinearLayout invested=infoPanel("투입",Color.rgb(112,166,255),"");
        if(virtualShort)panelRow(invested,"SHORT".equals(p.optString("leg_side"))?"숏 진입가":"롱 진입가",
            finite(entry)&&entry>0?usdt(entry)+" USDT":"—",PremiumUi.TEXT);
        else panelRow(invested,"매수가",finite(entry)&&entry>0?WonFormat.price(entry):"—",PremiumUi.TEXT);
        panelRow(invested,"수량",finite(qty)?number(qty):"—",PremiumUi.TEXT);
        panelRow(invested,virtualShort?"진입금액":"매수금액",finite(paid)?WonFormat.won(paid):"—",PremiumUi.TEXT);
        long boughtAt=rowTimestamp(p);
        LinearLayout when=infoPanel("시점",Color.rgb(176,150,255),"");
        panelRow(when,virtualShort?"진입 시각":"매수 시각",boughtAt>0?shortKst(boughtAt):fillTimeOf(p,"positions",sourceStrategy),Color.rgb(168,193,219));
        // 1.1.0 (owner 12-04): "DD:HH:MM (n/limit)" - elapsed days:hours:minutes; stock: trading session n of the limit (supply-demand 16), coin: days held / days allowed (hold_until)
        long nowMs=System.currentTimeMillis();
        String held;
        if(isStockPosition(p)){
            JSONObject holdDiag=p.optJSONObject("hold_diagnostic");
            held=HoldSessions.stockLabel(boughtAt,nowMs,"gmo".equals(sourceStrategy),holdDiag==null?0:holdDiag.optInt("hold_days",0));
        }else{
            held=HoldSessions.coinLabel(boughtAt,nowMs,HoldSessions.parseMillis(p.optString("hold_until","")));
        }
        if(held.isEmpty())held=holdDuration(boughtAt,nowMs);
        panelRow(when,"보유 기간",held.isEmpty()?"—":held,Color.rgb(168,193,219));
        // 1.0.4 (owner 12-04): the market score at the moment of the BUY (journal join in the ledger layer; entry_ctx for older stock rows)
        double buyScore=p.optDouble("buy_score",Double.NaN);
        if(!finite(buyScore)){JSONObject ctx=p.optJSONObject("entry_ctx");JSONObject ms=ctx==null?null:ctx.optJSONObject("market_score");if(ms!=null)buyScore=ms.optDouble("score",Double.NaN);}
        panelRow(when,virtualShort?"진입 시장점수":"매수 시장점수",finite(buyScore)?String.format(Locale.KOREA,"%+.1f",buyScore):"기록 없음",
            !finite(buyScore)?PremiumUi.MUTED:buyScore>0?ChartStyle.UP:buyScore<0?ChartStyle.DOWN:Color.rgb(168,193,219));
        LinearLayout lower=new LinearLayout(this);
        LinearLayout.LayoutParams lowerLp=new LinearLayout.LayoutParams(-1,-2);
        lowerLp.setMargins(0,dp(6),0,0);
        lower.addView(invested,new LinearLayout.LayoutParams(0,-1,1.15f));
        LinearLayout.LayoutParams whenLp=new LinearLayout.LayoutParams(0,-1,1f);
        whenLp.setMargins(dp(6),0,0,0);
        lower.addView(when,whenLp);
        body.addView(lower,lowerLp);
        bindFastVisiblePrice(p,scopeMarket,nowValue,dot,"","");

        // 1.8.0 (owner): 스와핑 / 마켓패닉 holdings can be sold by hand (whole position, paper); only the reference-bar / MA virtual shorts cannot
        if(withActions&&(!virtualShort||"swap".equals(sourceStrategy)||"panic".equals(sourceStrategy))){
            LinearLayout actions=new LinearLayout(this);
            actions.setPadding(0,dp(8),0,0);
            Button sell=button("강제매도",false,()->showManualSellInfo(p,sourceStrategy));
            sell.setTextSize(12);
            actions.addView(sell,new LinearLayout.LayoutParams(0,dp(35),1));
            Button policy=button("정책이력",false,()->openPolicyForPosition(p,sourceStrategy));
            policy.setTextSize(12);
            LinearLayout.LayoutParams pl=new LinearLayout.LayoutParams(0,dp(35),1);
            pl.setMargins(dp(6),0,0,0);
            actions.addView(policy,pl);
            // The buy reason stays available, but only when asked for.
            // The open/closed state lives in expandedBuyReasons, NOT in this view: the screen is rebuilt on
            // every refresh, and a view-local flag made the drawer close itself a few seconds after opening.
            final String reasonKey=holdingDrawerKey(p,scopeMarket,sourceStrategy);
            final TextView why=text(positionBuyReason(p),12);
            why.setTextColor(Color.rgb(181,202,221));
            why.setVisibility(expandedBuyReasons.contains(reasonKey)?View.VISIBLE:View.GONE);
            why.setPadding(0,dp(6),0,0);
            final Button reason=button(expandedBuyReasons.contains(reasonKey)?"매수 근거 ▴":"매수 근거 ▾",false,null);
            reason.setOnClickListener(v->{
                boolean show=!expandedBuyReasons.contains(reasonKey);
                if(show)expandedBuyReasons.add(reasonKey);else expandedBuyReasons.remove(reasonKey);
                why.setVisibility(show?View.VISIBLE:View.GONE);
                reason.setText(show?"매수 근거 ▴":"매수 근거 ▾");
            });
            reason.setTextSize(12);
            LinearLayout.LayoutParams rl=new LinearLayout.LayoutParams(0,dp(35),1);
            rl.setMargins(dp(6),0,0,0);
            actions.addView(reason,rl);
            body.addView(actions);
            body.addView(why);
        }
        tile.setContentDescription(nameOf(p)+" · 평가손익 "+(finite(pnl)?WonFormat.signed(pnl):"—")+
            (finite(rate)?" ("+signedPct(rate)+")":""));
        return tile;
    }
    private final java.util.Set<String> expandedBuyReasons=new java.util.HashSet<>();
    private String holdingDrawerKey(JSONObject p,String scopeMarket,String sourceStrategy){
        String uid=p.optString("position_uid","").trim();
        if(!uid.isEmpty())return "uid|"+uid;
        return scopeMarket+"|"+sourceStrategy+"|"+p.optString("code",p.optString("market",""))+"|"+
            p.optString("position_id",p.optString("source_position_id",""))+"|"+p.optString("tf","");
    }
    /** Numeric first profit target (0 = unknown). Saved plan first, then the legacy per-strategy fields. */
    private double firstProfitTargetValue(JSONObject p,String scopeMarket,String sourceStrategy){
        double planned=usefulNumber(p,"first_profit_target");
        if(finite(planned)&&planned>0)return planned;
        if("stock".equals(scopeMarket)&&("at".equalsIgnoreCase(sourceStrategy)||"기준봉".equals(sourceStrategy))){
            double t=usefulNumber(p,"exit_first_target");
            if(!finite(t)||t<=0)t=usefulNumber(p,"ref_bodytop");
            return finite(t)&&t>0?t:Double.NaN;
        }
        double t=usefulNumber(p,"first_target","target","target_price");
        return finite(t)&&t>0?t:Double.NaN;
    }
    /** Big two-line figure (key above, large value below) used for the result of a holding. */
    private TextView heroStat(LinearLayout parent,String key,String value,int color,float weight,TextView dot){
        LinearLayout col=new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        LinearLayout keyRow=new LinearLayout(this);
        keyRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView k=text(key,11);
        k.setTextColor(PremiumUi.MUTED);
        k.setSingleLine(true);
        keyRow.addView(k);
        if(dot!=null){
            LinearLayout.LayoutParams dlp=new LinearLayout.LayoutParams(dp(14),dp(14));
            dlp.setMargins(dp(3),0,0,0);
            keyRow.addView(dot,dlp);
        }
        col.addView(keyRow);
        TextView v=text(value,20);
        v.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        v.setTextColor(color);
        v.setPadding(0,dp(1),dp(4),0);
        autoSingle(v,13,20);
        col.addView(v,new LinearLayout.LayoutParams(-1,dp(30)));
        parent.addView(col,new LinearLayout.LayoutParams(0,-2,weight));
        return v;
    }
    /** Titled sub-panel: one category of information (e.g. exit levels, what was put in, timing). */
    private LinearLayout infoPanel(String title,int accent,String note){
        LinearLayout panel=new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(9),dp(6),dp(9),dp(7));
        panel.setBackground(bg(Color.rgb(16,22,31),Color.rgb(36,48,64),11));
        LinearLayout head=new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        View bar=new View(this);
        bar.setBackground(bg(accent,0,2));
        head.addView(bar,new LinearLayout.LayoutParams(dp(3),dp(11)));
        TextView t=text(title,11);
        t.setTypeface(null,Typeface.BOLD);
        t.setTextColor(ChartStyle.lighten(accent,.25f));
        t.setSingleLine(true);
        LinearLayout.LayoutParams tl=new LinearLayout.LayoutParams(0,-2,1);
        tl.setMargins(dp(6),0,0,0);
        head.addView(t,tl);
        if(note!=null&&!note.isEmpty()){
            TextView n=text(note,11);
            n.setTextColor(PremiumUi.MUTED);
            n.setSingleLine(true);
            head.addView(n);
        }
        panel.addView(head);
        return panel;
    }
    private void panelRow(LinearLayout panel,String key,String value,int color){
        LinearLayout row=new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView k=text(key,11);
        k.setTextColor(PremiumUi.MUTED);
        k.setSingleLine(true);
        row.addView(k,new LinearLayout.LayoutParams(0,dp(22),.7f));
        TextView v=text(value,13);
        v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        v.setTextColor(color);
        v.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        v.setSingleLine(true);
        autoSingle(v,8,13);                                              // 1.4.2 (owner): the holding period must not be cut off
        row.addView(v,new LinearLayout.LayoutParams(0,dp(22),1.6f));
        panel.addView(row);
    }
    /** One exit level: caption, price, and the distance from the buy price. */
    private void exitColumn(LinearLayout parent,String key,String value,String pct,int color,boolean second){
        LinearLayout col=new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        TextView k=text(key,11);
        k.setTextColor(PremiumUi.MUTED);
        k.setSingleLine(true);
        col.addView(k);
        LinearLayout line=new LinearLayout(this);
        line.setGravity(Gravity.CENTER_VERTICAL|Gravity.BOTTOM);
        TextView v=text(value,15);
        v.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        v.setTextColor(color);
        v.setSingleLine(true);
        autoSingle(v,11,15);
        line.addView(v,new LinearLayout.LayoutParams(0,dp(24),1));
        if(!pct.isEmpty()){
            TextView r=text(pct,12);
            r.setTextColor(ChartStyle.withAlpha(color,225));
            r.setBackground(bg(ChartStyle.withAlpha(color,34),0,8));
            r.setPadding(dp(6),dp(1),dp(6),dp(1));
            r.setSingleLine(true);
            line.addView(r);
        }
        col.addView(line);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);
        if(second)lp.setMargins(dp(10),0,0,0);
        parent.addView(col,lp);
    }
    /** First PROFIT target: the strategy's own saved plan first, then the legacy per-strategy fields. */
    private String firstProfitTargetText(JSONObject p,String sourceStrategy){
        double planned=usefulNumber(p,"first_profit_target");
        if(finite(planned)&&planned>0)return WonFormat.price(planned);
        return stockAtFirstTargetDisplay(p,sourceStrategy);
    }
    /** Nearest stop-loss price with the expected loss rate in brackets, number only. */
    private String stopLossText(JSONObject p){
        double price=usefulNumber(p,"stop_loss_price");
        if(!finite(price)||price<=0)return "미확인";
        double pct=p.optDouble("stop_loss_pct",Double.NaN);
        String rate=finite(pct)?String.format(Locale.KOREA,"%.1f%%",pct):"";
        return WonFormat.price(price)+(rate.isEmpty()?"":" ("+rate+")");
    }
    private String positionBuyReason(JSONObject r){
        // A concrete basis (reference-bar time/low/buy price, MA signal bar, MarketTrend RSI/Bollinger
        // facts) composed from the strategy's own stored facts replaces the generic ledger wording.
        String basis=r.optString("buy_basis","").trim();
        if(!basis.isEmpty())return basis;
        String actualReason=tradeReasonOf(r,"매수");
        String recorded=r.optString("buy_reason_source","");
        if(recorded.isEmpty()&&actualReason.equals("원장에 매수 사유가 기록되지 않음"))
            actualReason="매수체결 근거 미연결 · 원본 BUY 체결 확인 필요";
        else if(!recorded.isEmpty())actualReason="매수체결 근거 · "+actualReason;
        String originalSignal=r.optString("buy_signal_reason","").trim();
        if(!originalSignal.isEmpty()){
            String readable=trendWord(r,TradeExplanation.shortReason(originalSignal,"매수"));
            if(readable.startsWith("원본 판단코드 확인 필요"))
                readable="원본 신호코드 "+(originalSignal.length()>90?
                    originalSignal.substring(0,87)+"…":originalSignal);
            actualReason+="\n신호선정 근거 · "+readable;
        }
        return actualReason;
    }

    private final java.util.Map<String,Float> holdingsBoardMemory=new java.util.HashMap<>();
    private String holdingsBoardKey="";

    private void renderIntegratedPositions(){
        // 1.0.4 (owner 12-04): the link state lives only in the header; the extra row at the top of this page is removed
        java.util.List<IntegratedHolding> all=integratedHoldings();
        int shortHeld=0;
        for(IntegratedHolding h:all)if(isShortStrategy(h.scopeStrategy))shortHeld++;
        // 1.3.2 (owner 12-06): the virtual short holdings stay listed but are not in the count, the summed result or the donut
        TextView heading=text("통합 보유종목 · "+(all.size()-shortHeld)+"건"+(shortHeld>0?" (숏 "+shortHeld+"건 합계 제외)":""),19);
        heading.setTypeface(null,Typeface.BOLD);
        heading.setPadding(0,0,0,dp(8));
        content.addView(heading);
        if(all.isEmpty()){
            empty("주식·코인 전략에서 확인된 보유종목 없음");
            return;
        }
        int count=all.size();
        double[] pnls=new double[count],rates=new double[count];
        int profitN=0,lossN=0,unknownN=0;double sumPnl=0;int knownN=0;
        for(int i=0;i<count;i++){
            JSONObject row=all.get(i).row;
            pnls[i]=tradePnL(row,"positions");
            rates[i]=tradeReturnPct(row,"positions",pnls[i]);
            if(isShortStrategy(all.get(i).scopeStrategy))continue;                // 1.3.2: shown, never summed or counted
            if(!finite(pnls[i])){unknownN++;continue;}
            knownN++;sumPnl+=pnls[i];
            if(pnls[i]>0)profitN++;else if(pnls[i]<0)lossN++;
        }
        // Group by strategy, in the same order as the strategy tabs.
        java.util.LinkedHashMap<String,java.util.ArrayList<Integer>> groups=new java.util.LinkedHashMap<>();
        java.util.LinkedHashMap<String,String[]> groupDef=new java.util.LinkedHashMap<>();
        for(String m:new String[]{"stock","coin"})
            for(String[] def:strategyListHeld(m)){groups.put(m+"/"+def[0],new java.util.ArrayList<Integer>());groupDef.put(m+"/"+def[0],new String[]{m,def[0]});}
        for(int i=0;i<count;i++){
            java.util.ArrayList<Integer> list=groups.get(all.get(i).scopeMarket+"/"+all.get(i).scopeStrategy);
            if(list!=null)list.add(i);
        }
        java.util.ArrayList<SegmentBarView.Segment> byStrategy=new java.util.ArrayList<>();
        double maxSub=1;
        java.util.HashMap<String,Double> subtotal=new java.util.HashMap<>();
        for(String key:groups.keySet()){
            String[] d=groupDef.get(key);
            byStrategy.add(new SegmentBarView.Segment(strategyName(d[0],d[1]).replace("주식 ","").replace("코인 ","")+("coin".equals(d[0])?"(코)":"(주)"),
                groups.get(key).size(),IntegratedPalette.strategy(d[0],d[1])));
            double sub=0;boolean any=false;
            for(int idx:groups.get(key))if(finite(pnls[idx])){sub+=pnls[idx];any=true;}
            if(any){subtotal.put(key,sub);maxSub=Math.max(maxSub,Math.abs(sub));}
        }
        // 1.2.4 (#249): donut of the holdings per strategy + the summed result with three shape counters (was two text-and-bar rows and the fold buttons)
        java.util.ArrayList<HoldingsOverviewUi.Slice> slices=new java.util.ArrayList<>();
        for(String key:groups.keySet()){
            String[] d=groupDef.get(key);
            if(groups.get(key).isEmpty()||isShortStrategy(d[1]))continue;
            slices.add(new HoldingsOverviewUi.Slice(scopeTitle(d[0],d[1]),groups.get(key).size(),IntegratedPalette.strategy(d[0],d[1])));
        }
        String holdVisit="holdings/"+page;
        if(!holdVisit.equals(holdingsBoardKey)){holdingsBoardMemory.clear();holdingsBoardKey=holdVisit;}
        HoldingsOverviewUi overview=new HoldingsOverviewUi(this,slices,count-shortHeld,sumPnl,knownN>0,profitN,lossN,unknownN,holdingsBoardMemory);
        LinearLayout.LayoutParams overviewLp=new LinearLayout.LayoutParams(-1,-2);
        overviewLp.setMargins(0,0,0,dp(8));
        content.addView(overview.view(),overviewLp);

        for(String key:groups.keySet()){
            java.util.ArrayList<Integer> list=groups.get(key);
            if(list.isEmpty())continue;
            String[] d=groupDef.get(key);
            int accent=IntegratedPalette.strategy(d[0],d[1]);
            final String foldKey="pos/"+key;
            final boolean folded=isGroupCollapsed(foldKey);
            Double sub=subtotal.get(key);
            // Section header = a button: chevron, strategy, count and the summed holding P&L. The bar below it
            // stays visible when the section is folded.
            LinearLayout header=new LinearLayout(this);
            header.setGravity(Gravity.CENTER_VERTICAL);
            foldContainerStyle(header,folded,accent);
            header.setPadding(dp(10),dp(6),dp(10),dp(6));
            View dot=new View(this);
            dot.setBackground(bg(accent,0,6));
            header.addView(dot,new LinearLayout.LayoutParams(dp(11),dp(11)));
            TextView secTitle=text(scopeTitle(d[0],d[1])+" · "+list.size()+"종목",15);
            secTitle.setTypeface(null,Typeface.BOLD);
            secTitle.setSingleLine(true);
            LinearLayout.LayoutParams stLp=new LinearLayout.LayoutParams(0,-2,1);
            stLp.setMargins(dp(8),0,dp(6),0);
            header.addView(secTitle,stLp);
            LinearLayout sumCol=new LinearLayout(this);
            sumCol.setOrientation(LinearLayout.VERTICAL);
            sumCol.setGravity(Gravity.RIGHT);
            TextView sumKey=text(isShortStrategy(d[1])?"보유 손익 (합계 제외)":"보유 손익 합계",10);
            sumKey.setTextColor(PremiumUi.MUTED);
            sumKey.setGravity(Gravity.RIGHT);
            sumCol.addView(sumKey);
            TextView subText=text(sub==null?"—":WonFormat.signed(sub),15);
            subText.setTypeface(null,Typeface.BOLD);
            subText.setGravity(Gravity.RIGHT);
            if(sub!=null)paintProfit(subText,sub);
            sumCol.addView(subText);
            header.addView(sumCol);
            LinearLayout.LayoutParams pillLp=new LinearLayout.LayoutParams(-2,dp(30));
            pillLp.setMargins(dp(8),0,0,0);
            header.addView(foldPill(folded,accent),pillLp);
            header.setContentDescription(scopeTitle(d[0],d[1])+" "+list.size()+"종목 · "+
                (folded?"접힘":"펼침")+" · 탭하면 "+(folded?"펼치기":"접기"));
            header.setOnClickListener(v->setGroupsCollapsed(java.util.Collections.singletonList(foldKey),!folded));
            PremiumUi.tapMotion(header);
            LinearLayout.LayoutParams headerLp=new LinearLayout.LayoutParams(-1,-2);
            headerLp.setMargins(0,dp(8),0,0);
            content.addView(header,headerLp);
            SignedAmountBarView subBar=new SignedAmountBarView(this);
            subBar.set(sub==null?Double.NaN:sub,maxSub);
            LinearLayout.LayoutParams sbLp=new LinearLayout.LayoutParams(-1,dp(10));
            sbLp.setMargins(dp(6),dp(5),dp(6),dp(6));
            content.addView(subBar,sbLp);
            if(folded)continue;
            for(int idx:list){
                IntegratedHolding holding=all.get(idx);
                JSONObject p=holding.row;
                double pnl=pnls[idx],rate=rates[idx];
                LinearLayout tile=buildHoldingCard(p,holding.scopeMarket,holding.scopeStrategy,
                    pnl,rate,accent,false);
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
                lp.setMargins(0,0,0,dp(6));
                content.addView(tile,lp);
            }
        }
    }

    private void renderHome(){
        Stats selected=stats(market,strategy);
        // The 8-strategy recovery planner is READ-ONLY. It reports which
        // evidence path is active; it never labels a missed target a fill.
        JSONObject rt=copyCache().optJSONObject("strategy_runtime");
        JSONObject recovery=rt==null?null:rt.optJSONObject("recovery_scenarios_v092");
        JSONObject rows=recovery==null?null:recovery.optJSONObject("scenario_by_strategy");
        JSONObject decision=rows==null?null:rows.optJSONObject(market+"/"+strategy);
        if(decision!=null){
            String scenario=decision.optString("scenario","");
            String caption;
            switch(scenario){
                case "LIVE_VERIFIED":caption="정상 실시간 평가";break;
                case "RESTART_CATCH_UP":caption="연결 복구 · 원본 매도단계 재평가";break;
                case "CANDLE_GAP_EXIT_FIRST":caption="기준봉/1분봉 복구 · 보유종목 매도 우선";break;
                case "BROKER_FEED_DOWN":caption="실시간 연결 복구 대기";break;
                case "HELD_NOT_SUBSCRIBED":caption="보유종목 재구독 필요";break;
                case "NO_FRESH_EXIT_EVIDENCE":caption="유효한 매도 체결근거 대기";break;
                case "MARKET_CLOSED":caption="장외 · 다음 실시간 시세 대기";break;
                case "UNRESOLVED_EXECUTION":caption="미확정 체결 원장 대조";break;
                case "POLICY_MISSING":caption="원본 매매 정책 확인 필요";break;
                case "WAIT_ENTRY_SOURCE":caption="신규매수 실시간 근거 대기";break;
                default:caption="매매복구 상태 확인 중";break;
            }
            // Owner request 2026-11-20: footnote lines are removed; the LIVE/WAIT badge of the feed card carries the state.
            lastRecoveryCaption=caption;
        }
        if("stock".equals(market)&&"close".equals(strategy)){
            JSONObject diagnostic=ledger(market,strategy).optJSONObject("cw_runtime_diagnostic_v087");
            if(diagnostic!=null){
                String last=diagnostic.optString("last_scan","미기록");
                int requested=diagnostic.optInt("requested_shared_codes",0);
                int subscribed=diagnostic.optInt("subscribed_shared_codes",0);
                String reason=diagnostic.optString("last_error","").trim();
                String description="종가베팅 원본 스캔 "+last+
                    " · 공통시세 구독 "+subscribed+"/"+requested+
                    " · "+diagnostic.optString("status","확인 중");
                if(!reason.isEmpty())description+=" · 오류: "+reason;
                if(diagnostic.has("not_subscribed_count")
                    && diagnostic.optInt("not_subscribed_count",0)>0)
                    description+=" · 시세 미구독 "+diagnostic.optInt("not_subscribed_count",0)+"종목";
                if(!reason.isEmpty()){
                    TextView note=text("종가베팅 오류 · "+reason,11);
                    note.setTextColor(PremiumUi.LOSS);
                    note.setMaxLines(3);
                    content.addView(note,new LinearLayout.LayoutParams(-1,-2));
                }
            }
        }
        if("stock".equals(market)&&"gmo".equals(strategy)&&
           selected.positions.length()+selected.executions.length()+selected.research.length()==0){
            // Empty is the expected state of a committed fresh PAPER epoch.
            // A missing ledger, failed source read, and a verified empty
            // wallet are three DIFFERENT states; never treat count=0 as corruption.
            JSONObject diag=ledger(market,strategy).optJSONObject("load_diagnostic");
            String stage=diag==null?"":diag.optString("stage","");
            String upper=stage.toUpperCase(java.util.Locale.ROOT);
            boolean sourceFailed=selected.sourceError||
                upper.contains("ERROR")||upper.contains("CORRUPT")||
                upper.contains("FAILED")||upper.contains("UNREADABLE");
            if(sourceFailed||!selected.sourceReady){
                String message=sourceFailed
                    ?"수급매매 원장 조회 오류 · "+(stage.isEmpty()?"SOURCE_ERROR":stage)
                    :"수급매매 엔진 시작 대기 · 원장 조회 중";
                TextView status=text(message,11);
                status.setTextColor(sourceFailed?Color.rgb(255,119,133):PremiumUi.MUTED);
                content.addView(status,new LinearLayout.LayoutParams(-1,dp(22)));
            }
            // verified zero positions/executions is NORMAL and needs no warning
        }
        if(isShortStrategy(strategy)){renderShortBoard();return;}           // 1.1.7: own compact board, not the generic frame cards
        LinearLayout headline=new LinearLayout(this);headline.setGravity(Gravity.CENTER_VERTICAL);
        TextView title=text(strategyName(market,strategy),20);
        title.setTypeface(null,Typeface.BOLD);
        headline.addView(title,new LinearLayout.LayoutParams(0,dp(29),1));
        content.addView(headline,new LinearLayout.LayoutParams(-1,dp(32)));
        String feedName="stock".equals(market)?"키움 · KOSPI/KOSDAQ":"trend".equals(strategy)?"업비트 · KRW TOP50":"업비트 · KRW TOP35";
        View feedCardView=feedCard(market,feedName);
        content.addView(feedCardView,new LinearLayout.LayoutParams(-1,feedCardView.getTag()!=null?-2:dp(46)));

        // 1.2.4 (#249, owner: free UI): the strategy home as one compact board (result, count chips, time-frame chips, curve) instead of the stack of foldable cards
        final String boardId=market+"/"+strategy;
        java.util.Map<String,Float> boardMemory=strategyBoardMemory.get(boardId);
        if(boardMemory==null){boardMemory=new java.util.HashMap<>();strategyBoardMemory.put(boardId,boardMemory);}
        String boardVisit=boardId+"/"+page;
        if(!boardVisit.equals(strategyBoardKey)){boardMemory.remove("entered");strategyBoardKey=boardVisit;}
        java.util.ArrayList<StrategyBoardUi.Scope> boardScopes=new java.util.ArrayList<>();
        boardScopes.add(boardScope("all","전체",selected,null));
        if(StrategyDashboardScope.showFrameCharts(strategy)){
            String[] boardFrames="trend".equals(strategy)?new String[]{"30m","60m","day"}:new String[]{"5m","30m","60m","day"};
            for(String tf:boardFrames){
                if(strategyStopped(strategy,tf))continue;      // 1.4.2 (owner): a time frame stopped in 전략 운영 is hidden from the dashboard, shown again when it runs again
                boardScopes.add(boardScope(tf,tfLabel(tf),statsTf(market,strategy,tf),tf));
            }
        }
        java.util.List<AnalysisV0990.Trade> insightTrades;                    // 1.4.5 (owner): 패턴 / 개선 조건 are computed from this strategy's fills on every drawing
        try{insightTrades=AnalysisV0990.trades(selected.executions);}catch(Throwable e){insightTrades=new java.util.ArrayList<>();}
        StrategyBoardUi homeBoard=new StrategyBoardUi(this,boardId,IntegratedPalette.strategy(market,strategy),boardScopes,
            strategyBoardSel.get(boardId),boardMemory,new StrategyBoardUi.Host(){
                @Override public void go(String destination){page=destination;persistNavigation();showShell();}
                @Override public void remember(String key){strategyBoardSel.put(boardId,key);}
            },StrategyInsights.of(market,strategy,insightTrades));        // 1.4.5 (owner): 패턴 card, follows the fill history
        content.addView(homeBoard.view(),new LinearLayout.LayoutParams(-1,-2));
    }

    private final java.util.Map<String,java.util.Map<String,Float>> strategyBoardMemory=new java.util.HashMap<>();
    private final java.util.Map<String,String> strategyBoardSel=new java.util.HashMap<>();
    private String strategyBoardKey="";

    /** The numbers of one board scope (the whole strategy or one time frame) from the same Stats the old cards used. */
    private StrategyBoardUi.Scope boardScope(String key,String label,Stats q,String frame){
        StrategyBoardUi.Scope sc=new StrategyBoardUi.Scope();
        sc.key=key;sc.label=label;
        sc.total=q.total;sc.realized=q.realized;sc.unrealized=q.unrealized;sc.win=q.win;
        sc.holding=q.flowKnown||frame!=null?q.flowHolding:q.positions.length();
        sc.pending=frame!=null?q.flowPending:q.pending.length();
        sc.bought=q.flowBought;sc.sold=q.flowSold;
        if(frame==null)sc.holding=q.positions.length();
        RealizedTrend.Series series=uiSnapshot.trends.get(StrategyDashboardScope.trend(market,strategy,frame==null?"all":frame));
        if(series!=null)sc.series=series.values;
        return sc;
    }

    /** One time frame: header (fold state), confirmed/holding bars (always visible), then counts and trend. */
    private void addFrameCard(String tf,double scale){
        final String key="tf/"+market+"/"+strategy+"/"+tf;
        final boolean folded=isGroupCollapsed(key);
        final int accent=IntegratedPalette.strategy(market,strategy);
        Stats q=statsTf(market,strategy,tf);
        LinearLayout box=card();
        box.setPadding(dp(11),dp(8),dp(11),dp(8));
        foldContainerStyle(box,folded,accent);
        LinearLayout head=new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView name=text(tfLabel(tf),16);
        name.setTypeface(null,Typeface.BOLD);
        name.setSingleLine(true);
        head.addView(name,new LinearLayout.LayoutParams(0,dp(30),1));
        TextView total=text(finite(q.total)?WonFormat.signed(q.total):"—",15);
        total.setTypeface(null,Typeface.BOLD);
        total.setSingleLine(true);
        if(finite(q.total))paintProfit(total,q.total);
        LinearLayout.LayoutParams tl=new LinearLayout.LayoutParams(-2,dp(30));
        tl.setMargins(0,0,dp(8),0);
        head.addView(total,tl);
        head.addView(foldPill(folded,accent),new LinearLayout.LayoutParams(-2,dp(30)));
        box.addView(head);
        PnlSplitView split=new PnlSplitView(this);
        final double vault="coin".equals(market)&&"swap".equals(strategy)?swapVault(copyCache()):Double.NaN;   // 1.7.4
        split.set(finite(vault)&&finite(q.realized)?q.realized-vault:q.realized,q.unrealized,scale);
        LinearLayout.LayoutParams sl=new LinearLayout.LayoutParams(-1,dp(PnlSplitView.HEIGHT_DP));
        sl.setMargins(0,dp(2),0,0);
        box.addView(split,sl);
        if(finite(vault)){
            // 스와핑 금고: the 20 % of a positive month profit set aside (a loss month is made good from it); 확정 above excludes it
            LinearLayout vrow=new LinearLayout(this);
            vrow.setGravity(Gravity.CENTER_VERTICAL);
            vrow.setPadding(0,dp(2),0,dp(2));
            TextView vk=text("금고",12);vk.setTypeface(null,Typeface.BOLD);
            vrow.addView(vk,new LinearLayout.LayoutParams(dp(52),-2));
            TextView vh=text("매달 수익의 20% 따로 보관",11);vh.setTextColor(PremiumUi.MUTED);vh.setSingleLine(true);
            vrow.addView(vh,new LinearLayout.LayoutParams(0,-2,1));
            TextView vv=text(WonFormat.signed(vault),13);vv.setTypeface(null,Typeface.BOLD);vv.setSingleLine(true);paintProfit(vv,vault);
            vrow.addView(vv,new LinearLayout.LayoutParams(-2,-2));
            box.addView(vrow,new LinearLayout.LayoutParams(-1,-2));
        }
        if(!folded){
            LinearLayout counts=new LinearLayout(this);
            counts.setPadding(0,dp(6),0,dp(2));
            holdingStat(counts,"승률",pct(q.win),PremiumUi.TEXT,1f);
            holdingStat(counts,"보유",String.valueOf(q.flowHolding),PremiumUi.TEXT,.8f);
            holdingStat(counts,"대기",String.valueOf(q.flowPending),PremiumUi.TEXT,.8f);
            holdingStat(counts,"매수",String.valueOf(q.flowBought),PremiumUi.TEXT,.8f);
            holdingStat(counts,"매도",String.valueOf(q.flowSold),PremiumUi.TEXT,.8f);
            box.addView(counts);
            PnlSparklineView chart=new PnlSparklineView(this);
            RealizedTrend.Series series=uiSnapshot.trends.get(StrategyDashboardScope.trend(market,strategy,tf));
            if(series==null)series=new RealizedTrend.Series(new long[0],new double[0]);
            chart.setSeries(series,tfLabel(tf)+" 실현손익 추세");
            chart.setContentDescription(tfLabel(tf)+" 실현손익 추세, 최근 "+
                (series.values.length>0?WonFormat.signed(series.values[series.values.length-1]):"체결기록 없음"));
            box.addView(chart,new LinearLayout.LayoutParams(-1,dp(116)));
        }
        box.setContentDescription(tfLabel(tf)+" · 누적손익 "+money(q.total)+" · 확정 "+money(q.realized)+
            " · 보유 "+money(q.unrealized)+" · "+(folded?"접힘":"펼침")+" · 탭하면 "+(folded?"펼치기":"접기"));
        box.setOnClickListener(v->setGroupsCollapsed(java.util.Collections.singletonList(key),!folded));
        PremiumUi.tapMotion(box);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(0,dp(6),0,0);
        content.addView(box,lp);
    }

    private void addDashboardKpi(LinearLayout row,String glyph,String label,int value,String destination){
        LinearLayout tile=card();
        tile.setOrientation(LinearLayout.HORIZONTAL);
        tile.setGravity(Gravity.CENTER_VERTICAL);
        tile.setPadding(dp(6),dp(6),dp(5),dp(6));
        tile.setBackground(PremiumUi.rounded(this,PremiumUi.SURFACE,PremiumUi.LINE,12));
        int shade="pending".equals(glyph)?PremiumUi.WAIT:
            "sell".equals(glyph)?PremiumUi.PROFIT:accent();
        PremiumIconView mark=new PremiumIconView(this,glyph,shade);
        tile.addView(mark,new LinearLayout.LayoutParams(dp(25),dp(34)));
        LinearLayout summary=new LinearLayout(this);summary.setOrientation(LinearLayout.VERTICAL);
        TextView count=text(String.valueOf(value),24);
        count.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        count.setTextColor(PremiumUi.TEXT);
        autoSingle(count,17,24);
        summary.addView(count,new LinearLayout.LayoutParams(-1,dp(29)));
        TextView caption=text(label,12);
        caption.setTextColor(PremiumUi.MUTED);
        summary.addView(caption,new LinearLayout.LayoutParams(-1,dp(19)));
        tile.addView(summary,new LinearLayout.LayoutParams(0,dp(48),1));
        tile.setContentDescription(label+" "+value+"건, 목록 열기");
        tile.setOnClickListener(v->{page=destination;persistNavigation();showShell();});
        PremiumUi.tapMotion(tile);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(64),1);
        if(row.getChildCount()>0)lp.setMargins(dp(5),0,0,0);
        row.addView(tile,lp);
    }

    private LinearLayout chartView(String frame,String label){
        LinearLayout panel=card();
        PnlSparklineView chart=new PnlSparklineView(this);
        RealizedTrend.Series series=uiSnapshot.trends.get(
            StrategyDashboardScope.trend(market,strategy,frame));
        if(series==null)series=new RealizedTrend.Series(new long[0],new double[0]);
        chart.setSeries(series,label);
        chart.setContentDescription(label+" 실현손익 추세, 최근 "+
            (series.values.length>0?WonFormat.signed(series.values[series.values.length-1]):"체결기록 없음"));
        panel.addView(chart,new LinearLayout.LayoutParams(-1,dp(116)));
        return panel;
    }

    private void addTrendCard(String frame,String label,String pairedFrame){
        if(pairedFrame==null){
            LinearLayout full=chartView(frame,label);
            LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,dp(132));
            params.setMargins(0,dp(5),0,0);
            content.addView(full,params);
            return;
        }
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);
        row.addView(chartView(frame,label),new LinearLayout.LayoutParams(0,dp(152),1));
        LinearLayout.LayoutParams second=new LinearLayout.LayoutParams(0,dp(152),1);
        second.setMargins(dp(6),0,0,0);
        row.addView(chartView(pairedFrame,tfLabel(pairedFrame)),second);
        LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,dp(152));
        params.setMargins(0,dp(6),0,0);
        content.addView(row,params);
    }

    private void addLargeMoneyMetric(LinearLayout row,String glyph,String label,
                                      double amount,int accent){
        addLargeMoneyMetric(row,glyph,label,"",amount,accent);
    }
    /** Titled money figure; the caption says in words what kind of profit this is (confirmed or still open). */
    private void addLargeMoneyMetric(LinearLayout row,String glyph,String label,String caption,
                                      double amount,int accent){
        LinearLayout tile=new LinearLayout(this);tile.setOrientation(LinearLayout.VERTICAL);
        tile.setPadding(dp(9),dp(5),dp(7),dp(3));
        tile.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,11));
        LinearLayout labelRow=new LinearLayout(this);labelRow.setOrientation(LinearLayout.HORIZONTAL);
        TextView icon=text(glyph,12);icon.setTextColor(accent);
        labelRow.addView(icon,new LinearLayout.LayoutParams(dp(19),dp(17)));
        TextView cap=text(label,12);cap.setTextColor(PremiumUi.TEXT);cap.setTypeface(null,Typeface.BOLD);
        labelRow.addView(cap,new LinearLayout.LayoutParams(-1,dp(17)));
        tile.addView(labelRow);
        TextView value=text(WonFormat.signed(amount),21);
        value.setTypeface(null,Typeface.BOLD);autoSingle(value,13,21);
        paintProfit(value,amount);
        tile.addView(value,new LinearLayout.LayoutParams(-1,dp(30)));
        if(!caption.isEmpty()){
            TextView note=text(caption,11);note.setTextColor(PremiumUi.MUTED);note.setSingleLine(true);
            tile.addView(note,new LinearLayout.LayoutParams(-1,dp(16)));
        }
        tile.setContentDescription(label+" "+money(amount)+(caption.isEmpty()?"":" · "+caption));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);
        if(row.getChildCount()>0)lp.setMargins(dp(6),0,0,0);
        row.addView(tile,lp);
    }

    /** 0.8.9: the independent link monitor's state (Python thread, 10 s cadence) with its write time as "_at", or null when older than 90 s. */
    private JSONObject linkStateFresh(){
        try{
            android.content.SharedPreferences p=getSharedPreferences(LinkStatusBridgeV0760.PREFS,MODE_PRIVATE);
            long at=p.getLong("at",0L);
            if(System.currentTimeMillis()-at>=90000L)return null;
            JSONObject o=new JSONObject(p.getString("state","{}"));
            o.put("_at",at);
            return o;
        }catch(Throwable ignored){return null;}
    }

    private View feedCard(String m,String title){
        LinearLayout c=new LinearLayout(this);c.setOrientation(LinearLayout.HORIZONTAL);c.setGravity(Gravity.CENTER_VERTICAL);c.setPadding(dp(13),0,dp(13),0);
        c.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,14));
        JSONObject rt=copyCache().optJSONObject("realtime");JSONObject r=rt==null?null:rt.optJSONObject(m);boolean on=r!=null&&r.optBoolean("connected",false);
        // 0.8.9: this card reads a cached snapshot written by the service monitor loop; while the Python engine is busy / frozen that loop stands still and the card kept saying
        // "LIVE" although the independent link monitor (10 s, own thread) already showed the feed as down. The card now follows the FRESHER of the two and says when its own data is old.
        String staleNote="";
        long rtUpdated=r==null?0L:r.optLong("updated_at",0L),nowMs=System.currentTimeMillis();
        JSONObject linkNow=linkStateFresh();
        long linkAt=linkNow==null?0L:linkNow.optLong("_at",0L);
        String linkState=linkNow==null?"":linkNow.optString("stock".equals(m)?"kiwoom":"upbit","");
        if(on&&linkAt>rtUpdated+5000L&&("down".equals(linkState)||"bad".equals(linkState))){
            on=false;staleNote="연결 끊김 확인 (링크 점검 "+((nowMs-linkAt)/1000)+"초 전)";
        }else if(on&&rtUpdated>0L&&nowMs-rtUpdated>20000L&&!(linkAt>rtUpdated&&"ok".equals(linkState))){
            on=false;staleNote="상태 갱신 지연 "+((nowMs-rtUpdated)/1000)+"초 · 마지막 확인값 표시 중";
        }
        TextView dot=text("●",10);dot.setTextColor(on?Color.rgb(86,214,170):Color.rgb(255,176,92));c.addView(dot,new LinearLayout.LayoutParams(dp(20),dp(34)));
        LinearLayout copy=new LinearLayout(this);copy.setOrientation(LinearLayout.VERTICAL);copy.setGravity(Gravity.CENTER_VERTICAL);
        TextView t=text(title,13);t.setTypeface(null,Typeface.BOLD);t.setTextColor(Color.rgb(220,226,239));copy.addView(t);
        String d=r==null?"연결 확인 중":r.optString("detail","");int n=r==null?0:r.optInt("subscribed",0);
        if(!staleNote.isEmpty())d=staleNote;
        JSONObject runtime=copyCache().optJSONObject("strategy_runtime");
        JSONObject feed=runtime==null?null:runtime.optJSONObject("stock_feed");
        if("stock".equals(m)&&!on&&feed!=null&&staleNote.isEmpty()){
            String stage=feed.optString("stage",""),reason=feed.optString("detail","");
            if(!stage.isEmpty())d=stage+(reason.isEmpty()?"":" · "+reason);
        }
        TextView x=text((on?"실시간 수신":"시세 대기")+(n>0?" · 등록 "+n+"종목":"")+(d.isEmpty()?"":" · "+d),12);
        int feedColor=on?Color.rgb(62,224,181):
            HistorySelection.semantic(d)==-1?Color.rgb(255,119,133):
            Color.rgb(255,194,91);
        dot.setTextColor(feedColor);
        x.setMaxLines(2);x.setTextColor(feedColor);copy.addView(x);
        // 0.5.7: after-close data collection / storage, one short teal line (amber when paused); nothing in the daytime.
        JSONObject offhours=("stock".equals(m)&&feed!=null)?feed.optJSONObject("offhours"):null;
        boolean offLine=offhours!=null&&!offhours.optString("label","").isEmpty();
        if(offLine){
            TextView o=text(offhours.optString("label",""),12);
            o.setTextColor("paused".equals(offhours.optString("phase",""))?Color.rgb(255,194,91):Color.rgb(62,224,181));
            o.setMaxLines(1);copy.addView(o);
        }
        c.addView(copy,new LinearLayout.LayoutParams(0,offLine?-2:dp(42),1));
        TextView badge=text(on?"LIVE":"WAIT",11);badge.setGravity(Gravity.CENTER);badge.setTypeface(null,Typeface.BOLD);badge.setTextColor(feedColor);badge.setBackground(bg(Color.rgb(22,26,36),Color.rgb(48,54,70),10));c.addView(badge,new LinearLayout.LayoutParams(dp(54),dp(28)));
        if(offLine){c.setTag(Boolean.TRUE);c.setPadding(dp(13),dp(6),dp(13),dp(6));}
        if("stock".equals(m))c.setOnClickListener(v->showKiwoomFeedDiagnosis());
        return c;
    }

    private void showKiwoomFeedDiagnosis(){
        JSONObject all=copyCache(),engine=all.optJSONObject("strategy_runtime");
        JSONObject stock=engine==null?null:engine.optJSONObject("stock");
        JSONObject feed=engine==null?null:engine.optJSONObject("stock_feed");
        JSONObject stages=feed==null?null:feed.optJSONObject("preload");
        JSONObject transport=feed==null?null:feed.optJSONObject("transport");
        JSONObject probes=all.optJSONObject("broker_probe");
        JSONObject oauth=probes==null?null:probes.optJSONObject("kiwoom");
        JSONObject auth=all.optJSONObject("broker_storage");
        JSONObject liveFlags=engine==null?null:engine.optJSONObject("live_enabled");
        JSONObject mserverAuth=all.optJSONObject("mserver_auth");
        long lastFrame=feed==null?0L:feed.optLong("last_frame_ms",0L);
        String feedAge=lastFrame<=0L?"유효 체결 미수신":
            Math.max(0L,(System.currentTimeMillis()-lastFrame)/1000L)+"초 전";
        String orderMode=liveFlags==null?"확인 불가":
            liveFlags.optBoolean("stock",false)?"설정상 ON":"설정상 OFF";
        // Local MSERVER authorization is separate from broker OAuth and WS.
        String mserverState=mserverAuth==null?"상태 미수신":
            mserverAuth.optBoolean("ok",false)?"인증 완료":"인증 실패/대기";
        String credential=auth!=null&&auth.optBoolean("kiwoom_saved",false)?"키 저장됨":"키 미등록 / 복호화 실패";
        String oauthState=oauth==null?"인증검사 미실시":
            oauth.optBoolean("ok",false)?"REST 토큰 발급 성공":
            "REST 인증 실패 · "+oauth.optString("message","응답 없음");
        String msg="API 키: "+credential+"\n인증: "+oauthState+
            "\n전략 상태: "+(stock==null?"전략엔진 준비":stock.optString("status","확인 중"))+
            "\n진행 단계: "+(feed==null?"기록 없음":feed.optString("stage","없음"))+
            "\n상세: "+(feed==null?"":feed.optString("detail",""))+
            "\nWebSocket: "+(transport==null?"정보 없음":transport.optString("state","정보 없음"))+
            (transport==null?"":" · "+transport.optString("reason",""))+
            "\n구독 요청: "+(feed==null?0:feed.optInt("subscribed",0))+"종목"+
            "\n마지막 확인 체결: "+feedAge+
            "\nWS 세션: "+(feed!=null&&feed.optBoolean("ws_session_confirmed",false)?"구독 확인":"미확인")+
            "\n0B 처리 대기: "+(feed==null?0:feed.optInt("receive_queue_depth",0))+
            "개 / 최대 "+(feed==null?0:feed.optInt("receive_queue_high_water",0))+"개"+
            "\n수신 처리: "+(feed==null?0:feed.optInt("receive_packets_processed",0))+
            "건 · 만료/폐기 "+(feed==null?0:feed.optInt("receive_frames_discarded",0))+"건"+
            "\n큐 초과: "+(feed==null?0:feed.optInt("receive_queue_overflows",0))+
            "회 · 최대 처리 지연 "+(feed==null?0:feed.optInt("receive_max_lag_ms",0))+"ms"+
            "\n실주문 모드(주식): "+orderMode+
            "\nMSERVER: "+mserverState;
        if(stages!=null)msg+="\n사전 로딩: "+stages.optString("stage","")+
            (stages.optBoolean("failed",false)?" · 실패":"")+
            " · "+stages.optString("detail","");
        new AlertDialog.Builder(this).setTitle("키움 실시간 WAIT 원인 진단")
            .setMessage(msg)
            .setNegativeButton("닫기",null)
            .setNeutralButton("REST 인증검사",(d,w)->runBrokerProbe(false))
            .setPositiveButton("시세 재연결",(d,w)->restartFeeds())
            .show();
    }
    private void addMini(LinearLayout row,String label,String value){
        LinearLayout c=new LinearLayout(this);c.setOrientation(LinearLayout.VERTICAL);c.setGravity(Gravity.CENTER_VERTICAL);
        TextView a=text(label,12);a.setTextColor(Color.rgb(142,152,173));c.addView(a,new LinearLayout.LayoutParams(-1,dp(22)));
        TextView b=text(value,19);b.setTypeface(null,Typeface.BOLD);autoSingle(b,14,19);
        int baseline=Color.rgb(235,238,246);
        if(label.contains("손익")||label.contains("수익")){
            b.setTextColor(value.startsWith("-")||value.startsWith("−")?
                Color.rgb(255,119,133):value.startsWith("+")?
                Color.rgb(62,224,181):Color.rgb(255,194,91));
        }else b.setTextColor(colorByStatus(value,baseline));
        c.addView(b,new LinearLayout.LayoutParams(-1,dp(30)));
        row.addView(c,new LinearLayout.LayoutParams(0,dp(54),1));
    }

    private void addKpi(LinearLayout row,String label,String value){
        LinearLayout tile=card();tile.setGravity(Gravity.CENTER_VERTICAL);
        TextView caption=text(label,10);caption.setTextColor(Color.rgb(150,165,190));
        tile.addView(caption,new LinearLayout.LayoutParams(-1,dp(17)));
        TextView number=text(value,24);number.setTypeface(null,Typeface.BOLD);
        autoSingle(number,15,24);number.setTextColor(Color.rgb(241,248,255));
        tile.addView(number,new LinearLayout.LayoutParams(-1,dp(32)));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(66),1);
        if(row.getChildCount()>0)lp.setMargins(dp(6),0,0,0);
        row.addView(tile,lp);
    }

    private double usefulNumber(JSONObject r,String... fields){
        return num(r,fields);
    }
    private String scenarioSummary(JSONObject r){
        // Read-only hold diagnosis comes from the actual position.hold_days,
        // not from a guessed target price or the reference candle timestamp.
        String hold=r.optString("hold_exit_diagnostic","").trim();
        if(!hold.isEmpty())return "보유기간 / 매도 판단 · "+hold;
        String state=r.optString("exit_scenario",r.optString("next_exit_scenario",r.optString("sell_scenario",""))).trim();
        if(!state.isEmpty()&&!state.equalsIgnoreCase("null"))return "가까운 매도 조건 · "+state;
        double now=isStockPosition(r)?positionMark(r):
            usefulNumber(r,"last_price","current_price","market_price","price");
        double first=usefulNumber(r,"first_target","target","target_price","first_exit_price");
        double entry=usefulNumber(r,"entry_price","buy_price","avg_buy_price");
        if(finite(now)&&finite(first)&&first>0){
            if(now>=first)return "가까운 매도 조건 · 1차 목표가 도달 (체결 확인 필요)";
            return "가까운 매도 조건 · 1차 목표까지 "+pct((first/Math.max(now,.000001)-1)*100.0);
        }
        if(finite(now)&&finite(entry)&&entry>0)
            return "현재 손익률 "+pct((now/entry-1.0)*100.0)+" · 매도 조건 판정자료 부족";
        return "매도 조건 판정 대기 · 실시간 가격/목표가 확인 필요";
    }
    private String cellValue(JSONObject r,String kind,String key){
        if("positions".equals(kind)){
            switch(key){
                case "a":return "보유 "+number(usefulNumber(r,"qty","quantity","holding_qty"));
                case "b":return "매수가 "+formatMaybePrice(r,"entry_price","avg_buy_price","buy_price");
                case "c":
                    double last=positionMark(r);
                    return finite(last)?"현재가 "+WonFormat.price(last):"현재가 조회 중";
                default:return "1차 수익목표 "+stockAtFirstTargetDisplay(r,strategy);
            }
        }
        if("pending".equals(kind)){
            switch(key){
                case "a":return "점수 "+formatMaybeNumber(r,"score","signal_score");
                case "b":return "매수가 "+formatMaybePrice(r,"limit_price","entry_price","price");
                case "c":return "목표가 "+formatMaybePrice(r,"first_target","target","target_price");
                default:return "대기 상태 "+r.optString("status",r.optString("state","확인 중"));
            }
        }
        switch(key){
            case "a":return "구분 "+tradeSideOf(r);
            case "b":return "체결가 "+formatMaybePrice(r,"price","fill_price");
            case "c":return "체결량 "+formatMaybeNumber(r,"qty","quantity","fill_qty");
            default:return "순손익 "+formatMaybeMoney(r,"net_profit","net_realized","net_pnl","profit");
        }
    }
    private String formatMaybeNumber(JSONObject r,String... fields){
        double value=usefulNumber(r,fields);
        return finite(value)?number(value):"미기록";
    }
    private String formatMaybeMoney(JSONObject r,String... fields){
        double value=usefulNumber(r,fields);
        return finite(value)?money(value):"미기록";
    }
    private String formatMaybePrice(JSONObject r,String... fields){
        double value=usefulNumber(r,fields);
        return finite(value)?WonFormat.price(value):"미기록";
    }
    private void addGridCell(LinearLayout parent,String value){
        TextView t=text(value,13);
        int standard=Color.rgb(202,215,234);
        if(value.startsWith("순손익 ")||value.startsWith("현재 손익률 ")){
            double v=Double.NaN;
            try{v=Double.parseDouble(value.replaceAll("[^0-9.\\-]",""));}catch(Exception ignored){}
            t.setTextColor(Double.isNaN(v)?standard:v<0?Color.rgb(255,119,133):
                v>0?Color.rgb(62,224,181):Color.rgb(255,194,91));
        }else t.setTextColor(colorByStatus(value,standard));
        t.setPadding(dp(2),dp(4),dp(2),dp(4));t.setMaxLines(2);
        parent.addView(t,new LinearLayout.LayoutParams(0,-2,1));
    }
    private int historyStart(String kind,int total){
        String key=market+"/"+strategy+"/"+kind+"/"+activeHistoryFilter();
        if(!key.equals(historyContext)){
            historyContext=key;
            historyOffset=0;
        }
        historyOffset=HistoryPager.start(historyOffset,total);
        return historyOffset;
    }

    private void addHistoryPager(String kind,int total){
        if(total<=HistoryPager.PAGE_SIZE)return;
        int start=historyStart(kind,total),end=HistoryPager.end(start,total);
        LinearLayout navigation=new LinearLayout(this);
        navigation.setOrientation(LinearLayout.HORIZONTAL);
        navigation.setGravity(Gravity.CENTER_VERTICAL);
        navigation.setPadding(0,dp(4),0,dp(5));
        TextView count=text((start+1)+"~"+end+" / "+total+"건",12);
        count.setTextColor(Color.rgb(156,177,204));
        navigation.addView(count,new LinearLayout.LayoutParams(0,dp(42),1));
        Button previous=button("이전",false,()->{
            historyOffset=HistoryPager.previous(historyOffset,total);
            render();
        });
        previous.setEnabled(start>0);
        navigation.addView(previous,new LinearLayout.LayoutParams(dp(68),dp(40)));
        Button next=button("다음",true,()->{
            historyOffset=HistoryPager.next(historyOffset,total);
            render();
        });
        next.setEnabled(end<total);
        LinearLayout.LayoutParams np=new LinearLayout.LayoutParams(dp(68),dp(40));
        np.setMargins(dp(6),0,0,0);navigation.addView(next,np);
        content.addView(navigation,new LinearLayout.LayoutParams(-1,-2));
    }

    /** Exactly comparable numbers; never use a reference candle as BUY cost. */
    private double positionBuyPrice(JSONObject r){
        return usefulNumber(r,"entry_price","entry","avg_buy_price","buy_price");
    }
    private boolean isStockPosition(JSONObject r){
        String code=r.optString("code",r.optString("symbol","")).trim();
        return code.matches("A?[0-9]{6}");
    }
    private boolean stockQuoteCurrent(JSONObject r){
        if(!r.optBoolean("stock_quote_checked_v066",false))return false;
        if(!"FRESH".equals(r.optString("stock_quote_status","")))return false;
        long expiry=r.optLong("stock_quote_expires_ms",0L);
        long now=System.currentTimeMillis();
        return expiry>0 && now<=expiry && now>=expiry-12000L;
    }
    private String stockQuoteCaption(JSONObject r){
        if(!isStockPosition(r))return "";
        if(!r.optBoolean("stock_quote_checked_v066",false)){
            if(isTrendRow(r) &&
               "ORIGINAL_MT54_SAVED_MARK_NOT_LIVE".equals(r.optString("valuation_source",""))){
                double last=usefulNumber(r,"last_price","mark");
                if(finite(last)&&last>0)
                    return "마켓트렌드 마지막 저장 평가가 · "+
                        r.optString("valuation_at","시각 미기록")+" · 실시간 시세 아님";
            }
            return "키움 현재가 조회 준비 중 · 원장 저장가격과 별도";
        }
        String state=r.optString("stock_quote_status","");
        String venue=r.optString("stock_quote_venue","");
        String exchange=r.optString("stock_quote_exchange_at","");
        String received=r.optString("stock_quote_received_at","");
        String sourceAt="REST_FRESH".equals(state)||"LAST_REST".equals(state)?received:exchange;
        String moment=sourceAt.length()>=19?sourceAt.substring(0,10)+" "+sourceAt.substring(11,19):"시각 확인 중";
        if(stockQuoteCurrent(r))
            return "키움 "+venue+" 0B 실시간 체결 · "+moment+" KST";
        if("REST_FRESH".equals(state))
            return "키움 공식 REST 현재가(ka10001) · 조회 "+moment+" KST · WS 0B와 구분";
        if("LAST_0B".equals(state)||"FRESH".equals(state))
            return "키움 "+venue+" 마지막 실체결가 · "+moment+" KST · 새 체결 대기";
        if("LAST_REST".equals(state))
            return "키움 마지막 REST 조회가 · "+moment+" KST · 갱신 대기";
        if("LAST_LEDGER".equals(state))
            return "마지막 저장 평가가 · 실시간 시세 아님 · 키움 0B/REST 갱신 중";
        return "키움 개별 종목 0B·공식 현재가 조회 대기 · 원장 가격 별도 보존";
    }
    private String displayPositionMark(JSONObject r){
        double n=positionMark(r);
        return finite(n)&&n>0?WonFormat.price(n):"가격 조회 중";
    }
    private double positionMark(JSONObject r){
        if(isStockPosition(r)){
            // Only the separately proven market-price overlay may be shown.
            // REST and aged 0B are labelled as such, never promoted to LIVE.
            if(r.optBoolean("stock_quote_checked_v066",false))
                return usefulNumber(r,"stock_quote_display_price");
            // Trend P&L may show only an EXPLICITLY LABELLED original
            // saved valuation, not an executable KRX 0B/0D or live quote.
            if(isTrendRow(r) &&
               "ORIGINAL_MT54_SAVED_MARK_NOT_LIVE".equals(
                   r.optString("valuation_source","")))
                return usefulNumber(r,"last_price","mark");
            return Double.NaN;
        }
        return usefulNumber(r,"last_price","mark","current_price","market_price");
    }
    private double tradePnL(JSONObject r,String kind){
        if("positions".equals(kind)){
            if(isStockPosition(r)){
                double mark=positionMark(r);
                if(!finite(mark)||mark<=0)return Double.NaN;
                if(r.optBoolean("gmo",false)||"gmo".equalsIgnoreCase(r.optString("strategy",""))){
                    double qty=usefulNumber(r,"qty","quantity","holding_qty");
                    double acquisition=usefulNumber(r,"gmo_cost_basis");
                    double fee=usefulNumber(r,"gmo_sell_fee_rate");
                    double tax=usefulNumber(r,"gmo_sell_tax_rate");
                    if(finite(qty)&&qty>0&&finite(acquisition)&&acquisition>0
                       &&finite(fee)&&finite(tax)&&fee>=0&&tax>=0&&fee+tax<1)
                        return mark*qty*(1-fee-tax)-acquisition;
                }
                double liveEstimate=usefulNumber(r,"stock_quote_unrealized_estimate");
                if(finite(liveEstimate)&&stockQuoteCurrent(r))return liveEstimate;
                double entry=positionBuyPrice(r),qty=usefulNumber(r,"qty","quantity","holding_qty");
                if(finite(entry)&&entry>0&&finite(qty)&&qty>0)return (mark-entry)*qty;
                return Double.NaN;
            }
            double value=usefulNumber(r,"net_pnl","unrealized_pnl","paper_pnl","pnl");
            if(finite(value))return value;
            double entry=positionBuyPrice(r),mark=positionMark(r);
            double qty=usefulNumber(r,"qty","quantity","holding_qty");
            return finite(entry)&&entry>0&&finite(mark)&&mark>0&&finite(qty)&&qty>0
                ?(mark-entry)*qty:Double.NaN;
        }
        if("executions".equals(kind)&&"매도".equals(tradeSideOf(r)))
            return usefulNumber(r,"net_profit","net_realized","net_pnl","profit");
        return Double.NaN;
    }
    private double tradeReturnPct(JSONObject r,String kind,double profit){
        if("positions".equals(kind)){
            double entry=positionBuyPrice(r),mark=positionMark(r);
            double qty=usefulNumber(r,"qty","quantity","holding_qty");
            if(finite(profit)&&r.optBoolean("gmo",false)){
                double paid=usefulNumber(r,"gmo_cost_basis");
                if(finite(paid)&&paid>0)return profit/paid*100d;
            }
            if(finite(profit)&&finite(entry)&&entry>0&&finite(qty)&&qty>0)
                return profit/(entry*qty)*100d;
            return finite(entry)&&entry>0&&finite(mark)&&mark>0
                ?(mark/entry-1d)*100d:Double.NaN;
        }
        if("executions".equals(kind)&&"매도".equals(tradeSideOf(r))){
            double measured=usefulNumber(r,"realized_pct");
            if(finite(measured))return measured;
            double bought=usefulNumber(r,"buy_amount");
            if(finite(bought)&&bought>0&&finite(profit))return profit/bought*100d;
        }
        return Double.NaN;
    }
    private String signedPct(double value){
        return !finite(value)?"—":(value>0?"+":"")+number(value)+"%";
    }
    /** Two-level cards: a 10sp key followed by a 16sp value, not dense
     * label/value sentences spread across the entire panel.
     */
    private String stockAtFirstTargetDisplay(JSONObject position,String source){
        if(position==null)return "원장 확인 중";
        // D19/PC FIX31 stores the real durable first target under
        // exit_first_target; legacy D19 positions use ref_bodytop.
        // Neither is first_target (a candidate-preview-only field).
        if("stock".equals(market)&&
            ("at".equalsIgnoreCase(source)||"기준봉".equals(source))){
            double target=usefulNumber(position,"exit_first_target");
            if(!finite(target)||target<=0)
                target=usefulNumber(position,"ref_bodytop");
            return finite(target)&&target>0?WonFormat.price(target):
                "기준봉 상단 미확인";
        }
        double value=usefulNumber(position,"first_target","target","target_price");
        return finite(value)&&value>0?WonFormat.price(value):"미기록";
    }

    private TextView tradeMetricTile(LinearLayout row,String label,String value,boolean highlight){
        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setPadding(dp(9),dp(5),dp(7),dp(5));
        tile.setBackground(bg(Color.rgb(18,24,33),Color.rgb(39,52,69),10));
        TextView key=text(label,11);
        key.setGravity(Gravity.CENTER);
        key.setSingleLine(true);
        key.setTextColor(Color.rgb(151,172,195));
        tile.addView(key,new LinearLayout.LayoutParams(-1,dp(18)));
        TextView amount=text(value,16);
        amount.setTypeface(null,Typeface.BOLD);
        amount.setTextColor(highlight?Color.rgb(227,239,252):Color.rgb(205,219,236));
        amount.setSingleLine(true);
        amount.setGravity(Gravity.CENTER);
        amount.setEllipsize(android.text.TextUtils.TruncateAt.END);
        autoSingle(amount,12,16);
        tile.addView(amount,new LinearLayout.LayoutParams(-1,dp(24)));
        LinearLayout.LayoutParams cell=new LinearLayout.LayoutParams(0,dp(54),1);
        if(row.getChildCount()>0)cell.setMargins(dp(5),0,0,0);
        row.addView(tile,cell);
        return amount;
    }
    private TextView tradeStage(String value,int backgroundColor,int foreground){
        TextView chip=text(value,16);
        chip.setTypeface(null,Typeface.BOLD);
        chip.setGravity(Gravity.CENTER);
        chip.setTextColor(foreground);
        chip.setBackground(bg(backgroundColor,backgroundColor,12));
        return chip;
    }

    private Map<String,String> historyColumnValues(HistoryRow item,String kind){
        JSONObject r=item.row;
        Map<String,String> values=new HashMap<>();
        values.put("name",nameOf(r));
        values.put("strategy",HistorySelection.strategyTag(item.source,item.frame));
        values.put("side",tradeSideOf(r));
        values.put("when",fillTimeOf(r,kind,item.source));
        values.put("buy",Double.toString(positionBuyPrice(r)));
        values.put("current",Double.toString(positionMark(r)));
        values.put("price",Double.toString(num(r,"price","fill_price","limit_price")));
        values.put("qty",Double.toString(usefulNumber(r,"qty","quantity","holding_qty")));
        values.put("pnl",Double.toString(tradePnL(r,kind)));
        values.put("reason",tradeReasonOf(r,"executions".equals(kind)?
            tradeSideOf(r):"매수"));
        values.put("score",Double.toString(num(r,"score","signal_score","gmo_score")));
        values.put("status",r.optString("status",r.optString("state","")));
        return values;
    }

    private String tradeEvidenceKey(HistoryRow row){
        String symbol=row.row.optString("code",row.row.optString("market",""));
        String pid=row.row.optString("position_id",
            row.row.optString("source_position_id",""));
        return market+"|"+row.source+"|"+row.frame+"|"+symbol+"|"+pid+"|"+
            row.at+"|"+row.row.optString("id","");
    }

    private JSONObject readTradeEvidence(HistoryRow item){
        JSONObject evidence=tradeEvidenceCache.get(tradeEvidenceKey(item));
        return evidence==null?new JSONObject():evidence;
    }

    private void queryTradeHistoryEvidence(java.util.List<HistoryRow> pageRows){
        if(pageRows==null||pageRows.isEmpty()||!Python.isStarted())return;
        JSONArray requests=new JSONArray();
        java.util.ArrayList<String> requestedKeys=new java.util.ArrayList<>();
        for(HistoryRow item:pageRows){
            if(requests.length()>=40)break;
            JSONObject row=item.row;
            String pid=row.optString("position_id",
                row.optString("source_position_id",""));
            String symbol=row.optString("code",row.optString("market",""));
            if(pid.isEmpty()||symbol.isEmpty())continue;
            String key=tradeEvidenceKey(item);
            // A SELL with no post-sale quotes is not a permanently empty
            // record: genuine public ticks can arrive after this UI opens.
            // Requery that read-only study every 20 s without touching orders.
            boolean isSell="매도".equals(tradeSideOf(row));
            long lastFetched=tradeEvidenceFetchedAt.getOrDefault(key,0L);
            if(tradeEvidenceCache.containsKey(key)&&
                (!isSell || SystemClock.uptimeMillis()-lastFetched<POST_SALE_REFRESH_MS))
                continue;
            if(!pendingTradeEvidence.add(key))continue;
            try{
                JSONObject request=new JSONObject();
                request.put("key",key).put("market",market)
                    .put("strategy",item.source).put("frame",item.frame)
                    .put("symbol",symbol).put("position_id",pid)
                    .put("side","매도".equals(tradeSideOf(row))?"SELL":"BUY")
                    .put("execution_id",row.optString("id",""))
                    .put("at",item.at);
                requests.put(request);
                requestedKeys.add(key);
            }catch(Exception e){pendingTradeEvidence.remove(key);}
        }
        if(requestedKeys.isEmpty())return;
        final String payload=requests.toString();
        io.execute(()->{
            try{
                File rootDir=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
                String value=Python.getInstance()
                    .getModule("trade_history_evidence_v057")
                    .callAttr("lookup_batch",rootDir.getAbsolutePath(),payload).toString();
                JSONObject result=new JSONObject(value);
                for(String key:requestedKeys){
                    JSONObject found=result.optJSONObject(key);
                    tradeEvidenceCache.put(key,found==null?new JSONObject():found);
                    tradeEvidenceFetchedAt.put(key,SystemClock.uptimeMillis());
                }
                // Bound view cache independently of SQLite and order state.
                if(tradeEvidenceCache.size()>1500){
                    tradeEvidenceCache.clear();
                    tradeEvidenceFetchedAt.clear();
                }
            }catch(Exception err){
                // A transient/missing research DB is not an order error.
                // Cache unknown rather than an exception->render->retry loop.
                for(String key:requestedKeys){
                    tradeEvidenceCache.put(key,new JSONObject());
                    tradeEvidenceFetchedAt.put(key,SystemClock.uptimeMillis());
                }
                new RuntimeCrashStore(this).add("trade_history_read_only_evidence",err);
            }finally{
                for(String key:requestedKeys)pendingTradeEvidence.remove(key);
            }
            main.post(()->{
                if(!isFinishing()&&!isDestroyed()&&
                    ("executions".equals(page)||"policyHistory".equals(page)))render();
            });
        });
    }

    private void historyEvidenceCell(LinearLayout row,String title,String value,int widthDp){
        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setPadding(dp(8),dp(3),dp(6),dp(3));
        tile.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,6));
        TextView head=text(title,12);head.setTextColor(PremiumUi.MUTED);
        head.setSingleLine(true);tile.addView(head,new LinearLayout.LayoutParams(-1,dp(19)));
        TextView detail=text(value,12);detail.setSingleLine(true);
        detail.setTextColor(PremiumUi.TEXT);
        detail.setEllipsize(android.text.TextUtils.TruncateAt.END);
        tile.addView(detail,new LinearLayout.LayoutParams(-1,dp(23)));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(dp(widthDp),dp(48));
        lp.setMargins(0,0,dp(5),0);row.addView(tile,lp);
    }

    private String evidenceValue(JSONObject evidence,String key,String suffix){
        return evidence.has(key)&&!evidence.isNull(key)
            ?evidence.optString(key)+suffix:"미기록";
    }

    private void renderExecutionEvidenceStrip(LinearLayout panel,HistoryRow item){
        JSONObject r=item.row,e=readTradeEvidence(item);
        boolean sell="매도".equals(tradeSideOf(r));
        String rowKey=tradeEvidenceKey(item);
        boolean loading=pendingTradeEvidence.contains(rowKey);
        HorizontalScrollView details=new HorizontalScrollView(this);
        details.setHorizontalScrollBarEnabled(true);
        details.setFillViewport(false);
        LinearLayout fields=new LinearLayout(this);
        fields.setOrientation(LinearLayout.HORIZONTAL);
        fields.setPadding(0,dp(4),0,dp(5));
        historyEvidenceCell(fields,"매매전략",HistorySelection.strategyTag(item.source,item.frame),112);
        if(r.has("ma_v061_kind_label")){
            historyEvidenceCell(fields,"MA 신호유형",
                r.optString("ma_v061_kind_label",""),143);
        }
        historyEvidenceCell(fields,"체결시각",fillTimeOf(r,"executions",item.source),148);
        // 1.7.3 (owner 2026-12-13): the reference-bar / D-day / buy-day cell is gone (the reference-bar strategy is retired)
        historyEvidenceCell(fields,"체결구분",tradeSideOf(r),78);
        historyEvidenceCell(fields,"체결가",formatMaybePrice(r,"price","fill_price"),116);
        historyEvidenceCell(fields,"체결수량",formatMaybeNumber(r,"qty","fill_qty"),106);
        if(isTrendRow(r)){
            // Original MT54 source JOIN by immutable native position_id.
            // A missing source BUY is visibly unknown, never inferred from
            // candle high/low or matched by symbol alone.
            historyEvidenceCell(fields,"마켓트렌드 원본 매수가",
                formatMaybePrice(r,"entry_price","buy_price"),150);
            if(sell){
                double net=tradePnL(r,"executions");
                historyEvidenceCell(fields,"원본 실현손익",
                    formatMaybeMoney(r,"net_profit","net_pnl"),132);
                historyEvidenceCell(fields,"원본 매도수익률",
                    signedPct(tradeReturnPct(r,"executions",net)),125);
            }
        }
        // 1.7.3: the judgement-score cell is gone (the score system is retired)
        String verifiedBasis=e.optString("verified_trade_basis","");
        historyEvidenceCell(fields,"매수·매도 근거",
            verifiedBasis.isEmpty()?tradeReasonOf(r,tradeSideOf(r)):verifiedBasis,
            verifiedBasis.isEmpty()?250:475);
        if(!sell && e.has("entry_signal_reason"))
            historyEvidenceCell(fields,"MA 실제 진입신호",
                e.optString("entry_signal_reason",""),310);
        if(!sell && e.has("entry_signal_ma120_delta"))
            historyEvidenceCell(fields,"매수봉 MA120 기울기",
                e.optString("entry_signal_ma120_delta",""),138);
        if(!sell && e.has("entry_signal_source"))
            historyEvidenceCell(fields,"후보 기록 출처",
                e.optString("entry_signal_source",""),245);
        historyEvidenceCell(fields,"AI 연계 출처",evidenceValue(e,"ai_source_count","개"),115);
        historyEvidenceCell(fields,"AI 검증 요인",evidenceValue(e,"ai_factor_count","개"),115);
        // 1.7.3: the realized-return cell is gone (the realized return is already shown in the top card)
        String postHigh=!sell?"매도 전 · 해당없음":
            e.has("post_sale_peak")?money(e.optDouble("post_sale_peak")):
            loading?"자료 불러오는 중":
            e.has("post_sale_state")?"실제 후속 시세 미관측":
            "매도후 추적원장 연결 대기";
        historyEvidenceCell(fields,"매도 이후 고가",postHigh,182);
        historyEvidenceCell(fields,"매수가 대비 고가",
            !sell?"매도 전":evidencePercent3(e,"post_sale_peak_pct_from_buy"),154);
        String postState=!sell?"아직 매도 체결 없음":
            (e.has("post_sale_anchor_kind")?
                ("PARTIAL_SELL".equals(e.optString("post_sale_anchor_kind"))?
                    "부분매도 후 · ":"전량매도 후 · "):"")+
            (loading?"조회 중":
             e.has("post_sale_state")?e.optString("post_sale_state",""):
             "후속 관측 기록 미연결");
        historyEvidenceCell(fields,"후속 관측상태",postState,196);
        historyEvidenceCell(fields,"원본 포지션 ID",
            r.optString("position_id",r.optString("source_position_id","미기록")),210);
        details.addView(fields,new HorizontalScrollView.LayoutParams(-2,-2));
        panel.addView(details,new LinearLayout.LayoutParams(-1,dp(56)));
        // An actual signal such as "MA5/10/20/60 slope turns positive below
        // MA120" cannot be read in a one-line 250dp ellipsized cell. Show
        // the full evidence text separately from exchange quote provenance.
        if(!verifiedBasis.isEmpty()){
            TextView basis=text("매매조건·체결 근거  "+verifiedBasis,12);
            basis.setTextColor(Color.rgb(181,202,221));
            basis.setMaxLines(7);
            panel.addView(basis,new LinearLayout.LayoutParams(-1,-2));
        }else{
            // 1.7.3 (owner 2026-12-13: "why is the buy / sell basis not kept, in every coin strategy"): the one-line cell above cuts the sentence,
            // so the full reason is written out, with the prices of the trade it belongs to.
            String reason=tradeReasonOf(r,tradeSideOf(r));
            StringBuilder line=new StringBuilder(sell?"매도 근거  ":"매수 근거  ").append(reason);
            String px=formatMaybePrice(r,"price","fill_price");
            String entryPx=formatMaybePrice(r,"entry_price","buy_price");
            if(sell&&!"미기록".equals(entryPx)&&!"미기록".equals(px))line.append(" · 매수가 ").append(entryPx).append(" → 매도가 ").append(px);
            else if(!sell&&!"미기록".equals(px))line.append(" · 체결가 ").append(px);
            if(r.has("realized_pct")&&!r.isNull("realized_pct"))line.append(" · 실현 ").append(signedPct(r.optDouble("realized_pct")));
            TextView full=text(line.toString(),12);
            full.setTextColor(Color.rgb(181,202,221));
            full.setMaxLines(4);
            panel.addView(full,new LinearLayout.LayoutParams(-1,-2));
        }
        if(!sell && e.has("candidate_reason")){
            TextView sourceReason=text("원본 매수후보 판단 · "+
                e.optString("candidate_reason",""),12);
            sourceReason.setTextColor(Color.rgb(181,202,221));
            sourceReason.setMaxLines(4);
            panel.addView(sourceReason,new LinearLayout.LayoutParams(-1,-2));
        }
    }

    /** All fills (buys and sells) that belong to ONE unique trade id, oldest first. */
    private static final class TradeGroup {
        final String key;
        final java.util.ArrayList<HistoryRow> rows=new java.util.ArrayList<>();
        TradeGroup(String key){this.key=key;}
    }
    private String lastRecoveryCaption="";
    private final java.util.Set<String> expandedTradeGroups=new java.util.HashSet<>();

    private String tradeGroupKey(HistoryRow item){
        JSONObject r=item.row;
        String uid=r.optString("position_uid","").trim();
        if(!uid.isEmpty())return "uid|"+uid;
        String pid=r.optString("position_id",r.optString("source_position_id","")).trim();
        String code=r.optString("code",r.optString("market",r.optString("symbol",""))).trim();
        if(!pid.isEmpty()&&!code.isEmpty())
            return "pid|"+market+"|"+item.source+"|"+item.frame+"|"+code+"|"+pid;
        return "row|"+tradeEvidenceKey(item);
    }
    /** Groups keep the order of the filtered/sorted list; a group shows ALL of its fills, not only the filtered ones. */
    private java.util.ArrayList<TradeGroup> groupExecutions(java.util.List<HistoryRow> full,
                                                            java.util.List<HistoryRow> filtered){
        java.util.HashMap<String,TradeGroup> byKey=new java.util.HashMap<>();
        for(HistoryRow row:full){
            String key=tradeGroupKey(row);
            TradeGroup g=byKey.get(key);
            if(g==null){g=new TradeGroup(key);byKey.put(key,g);}
            g.rows.add(row);
        }
        java.util.ArrayList<TradeGroup> ordered=new java.util.ArrayList<>();
        java.util.HashSet<String> seen=new java.util.HashSet<>();
        for(HistoryRow row:filtered){
            String key=tradeGroupKey(row);
            if(!seen.add(key))continue;
            TradeGroup g=byKey.get(key);
            if(g!=null)ordered.add(g);
        }
        for(TradeGroup g:ordered)
            java.util.Collections.sort(g.rows,(a,b)->Long.compare(a.at,b.at));
        return ordered;
    }
    private String shortKst(long ms){
        if(ms<=0)return "시각 미기록";
        java.text.SimpleDateFormat f=new java.text.SimpleDateFormat("MM.dd HH:mm",Locale.KOREA);
        f.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Seoul"));
        return f.format(new java.util.Date(ms));
    }
    private String holdDuration(long from,long to){
        if(from<=0||to<=from)return "";
        long minutes=(to-from)/60000L;
        if(minutes<60)return Math.max(1,minutes)+"분";
        long hours=minutes/60;
        if(hours<48)return hours+"시간 "+(minutes%60)+"분";
        return (hours/24)+"일 "+(hours%24)+"시간";
    }
    private double fillQty(JSONObject r){return usefulNumber(r,"fill_qty","qty","sell_qty","quantity");}
    private double fillPrice(JSONObject r){return usefulNumber(r,"price","fill_price");}

    private LinearLayout buildTradeGroupCard(TradeGroup g){
        java.util.ArrayList<HistoryRow> buys=new java.util.ArrayList<>(),sells=new java.util.ArrayList<>();
        for(HistoryRow row:g.rows){
            if("매도".equals(tradeSideOf(row.row)))sells.add(row);else buys.add(row);
        }
        HistoryRow lead=g.rows.get(0);
        int accent=IntegratedPalette.strategy(market,lead.source);
        double buyQty=0,buyAmount=0;boolean buyKnown=false,amountKnown=true;
        for(HistoryRow b:buys){
            double q=fillQty(b.row),pr=fillPrice(b.row);
            double amt=usefulNumber(b.row,"buy_amount");
            if(finite(q)&&q>0){buyQty+=q;buyKnown=true;}
            if(finite(amt)&&amt>0)buyAmount+=amt;
            else if(finite(q)&&q>0&&finite(pr)&&pr>0)buyAmount+=q*pr;
            else amountKnown=false;
        }
        double sellQty=0,sellAmount=0,pnl=0,costOfSold=0;boolean pnlKnown=false,sellKnown=false;
        double rateSum=0;int rateCount=0;
        long[] sellAts=new long[sells.size()];
        for(int i=0;i<sells.size();i++){
            HistoryRow s=sells.get(i);
            sellAts[i]=s.at;
            double q=fillQty(s.row),pr=fillPrice(s.row);
            if(finite(q)&&q>0){sellQty+=q;sellKnown=true;if(finite(pr)&&pr>0)sellAmount+=q*pr;}
            double pp=tradePnL(s.row,"executions");
            if(finite(pp)){pnl+=pp;pnlKnown=true;}
            double bought=usefulNumber(s.row,"buy_amount");
            if(finite(bought)&&bought>0)costOfSold+=bought;
            double rr=tradeReturnPct(s.row,"executions",pp);
            if(finite(rr)){rateSum+=rr;rateCount++;}
        }
        double rate=pnlKnown&&costOfSold>0?pnl/costOfSold*100d:rateCount>0?rateSum/rateCount:Double.NaN;
        int state=sells.isEmpty()?0:(buyKnown&&sellKnown&&sellQty<buyQty*0.999?1:2);
        double avgBuy=buyKnown&&amountKnown&&buyQty>0?buyAmount/buyQty:
            (buys.isEmpty()?usefulNumber(sells.get(0).row,"buy_price","entry_price"):fillPrice(buys.get(0).row));
        double avgSell=sellKnown&&sellAmount>0?sellAmount/sellQty:Double.NaN;
        long buyAt=buys.isEmpty()?0L:buys.get(0).at;
        long lastSell=0;for(long t:sellAts)lastSell=Math.max(lastSell,t);
        int tone=state==0?Color.rgb(255,201,94):!finite(rate)&&!pnlKnown?Color.rgb(160,172,190):
            (pnlKnown?pnl:rate)>=0?ChartStyle.UP:ChartStyle.DOWN;

        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.HORIZONTAL);
        tile.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,13));
        View stripe=new View(this);
        stripe.setBackground(bg(accent,0,2));
        LinearLayout.LayoutParams stripeLp=new LinearLayout.LayoutParams(dp(4),-1);
        stripeLp.setMargins(dp(7),dp(9),0,dp(9));
        tile.addView(stripe,stripeLp);
        LinearLayout body=new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(10),dp(8),dp(10),dp(8));
        tile.addView(body,new LinearLayout.LayoutParams(0,-2,1));

        LinearLayout top=new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        String chipText=state==0?"보유 중":state==1?"일부 청산":"청산";
        TextView chip=tradeStage(chipText,ChartStyle.withAlpha(tone,40),tone);
        chip.setTextSize(13);
        top.addView(chip,new LinearLayout.LayoutParams(dp(66),dp(30)));
        TextView symbol=text(nameOf(lead.row)+btcTag(lead.row)+" · "+HistorySelection.strategyTag(lead.source,lead.frame)+
            (isTrendRow(lead.row)?" · 트렌드":""),15);
        symbol.setTypeface(null,Typeface.BOLD);
        symbol.setSingleLine(true);
        symbol.setEllipsize(android.text.TextUtils.TruncateAt.END);
        bindSymbolFourTap(symbol,lead.row,market);
        LinearLayout.LayoutParams sl=new LinearLayout.LayoutParams(0,dp(30),1);
        sl.setMargins(dp(8),0,dp(6),0);
        top.addView(symbol,sl);
        String pillText=state==0?"진행":finite(rate)?signedPct(rate):"—";
        TextView pill=text(pillText,16);
        pill.setTypeface(null,Typeface.BOLD);
        pill.setGravity(Gravity.CENTER);
        pill.setSingleLine(true);
        pill.setTextColor(tone);
        pill.setPadding(dp(10),0,dp(10),0);
        pill.setBackground(bg(ChartStyle.withAlpha(tone,34),ChartStyle.withAlpha(tone,90),12));
        top.addView(pill,new LinearLayout.LayoutParams(-2,dp(30)));
        body.addView(top);

        TradeCycleView cycle=new TradeCycleView(this);
        long now=System.currentTimeMillis();
        String duration=state==0?holdDuration(buyAt,now):holdDuration(buyAt,lastSell);
        cycle.set(buys.isEmpty()?"기록 없음":shortKst(buyAt),finite(avgBuy)&&avgBuy>0?WonFormat.price(avgBuy):"—",
            sells.isEmpty()?"":shortKst(lastSell),finite(avgSell)?WonFormat.price(avgSell):"—",
            duration,buyAt,sellAts,state,rate);
        LinearLayout.LayoutParams cl=new LinearLayout.LayoutParams(-1,dp(72));
        cl.setMargins(0,dp(6),0,dp(4));
        body.addView(cycle,cl);

        double shownQty=state==0?buyQty:(sellKnown?sellQty:buyQty);
        LinearLayout row1=new LinearLayout(this);
        holdingStat(row1,"수량",buyKnown||sellKnown?number(shownQty):"—",PremiumUi.TEXT,.8f);
        holdingStat(row1,"매수금액",buyKnown&&amountKnown&&buyAmount>0?WonFormat.won(buyAmount):"—",PremiumUi.TEXT,1f);
        holdingStat(row1,state==0?"실현손익":"실현손익",state==0||!pnlKnown?"—":WonFormat.signed(pnl),tone,1.3f);
        body.addView(row1);

        // 0.5.4 (#169): the reward / risk recorded at the BUY (first target gain : stop loss), taken from the first fill that carries it.
        JSONObject entryRr=null;
        for(HistoryRow hr:g.rows){
            JSONObject found=hr.row.optJSONObject("entry_rr");
            if(found!=null&&finite(found.optDouble("ratio",Double.NaN))){entryRr=found;break;}
        }
        LinearLayout rowRr=new LinearLayout(this);
        String rrValue="기록 없음",rrLevels="—";
        int rrColor=PremiumUi.MUTED;
        if(entryRr!=null){
            double ratio=entryRr.optDouble("ratio",Double.NaN);
            rrValue="1 : "+String.format(Locale.US,"%.2f",ratio);
            double gainPct=entryRr.optDouble("gain_pct",Double.NaN),lossPct=entryRr.optDouble("loss_pct",Double.NaN);
            if(finite(gainPct)&&finite(lossPct))
                rrLevels=String.format(Locale.US,"+%.1f%% / -%.1f%%",gainPct,lossPct);
            rrColor=ratio<=0.5d?Color.rgb(255,174,188):PremiumUi.TEXT;
        }
        holdingStat(rowRr,"매수시 손익비",rrValue,rrColor,1f);
        holdingStat(rowRr,"1차 익절 / 손절",rrLevels,PremiumUi.TEXT,1.3f);
        body.addView(rowRr);

        final String groupKey=g.key;
        boolean open=expandedTradeGroups.contains(groupKey);
        Button toggle=button((open?"체결 "+g.rows.size()+"건 접기  ▴":"체결 "+g.rows.size()+"건 보기  ▾"),false,()->{
            if(!expandedTradeGroups.remove(groupKey))expandedTradeGroups.add(groupKey);
            render();
        });
        toggle.setTextSize(12);
        LinearLayout.LayoutParams tl=new LinearLayout.LayoutParams(-1,dp(36));
        tl.setMargins(0,dp(8),0,0);
        body.addView(toggle,tl);
        if(open)for(HistoryRow fill:g.rows)addTradeFillLine(body,fill);
        tile.setContentDescription(nameOf(lead.row)+" · "+chipText+
            (pnlKnown?" · 실현손익 "+WonFormat.signed(pnl):""));
        return tile;
    }
    /** One fill inside an opened trade card, with the existing read-only evidence detail. */
    private void addTradeFillLine(LinearLayout parent,HistoryRow fill){
        boolean sell="매도".equals(tradeSideOf(fill.row));
        int color=sell?Color.rgb(255,174,188):Color.rgb(118,245,208);
        LinearLayout line=new LinearLayout(this);
        line.setGravity(Gravity.CENTER_VERTICAL);
        line.setPadding(0,dp(6),0,0);
        TextView tag=tradeStage(sell?"매도":"매수",sell?Color.rgb(79,34,46):Color.rgb(28,72,67),color);
        tag.setTextSize(12);
        line.addView(tag,new LinearLayout.LayoutParams(dp(46),dp(26)));
        double q=fillQty(fill.row),pr=fillPrice(fill.row),pp=tradePnL(fill.row,"executions");
        String text=shortKst(fill.at)+"  ·  "+(finite(pr)&&pr>0?WonFormat.price(pr):"가격 미기록")+
            " × "+(finite(q)?number(q):"—")+(sell&&finite(pp)?"  ·  "+WonFormat.signed(pp):"");
        TextView info=text(text,12);
        info.setTextColor(Color.rgb(205,219,236));
        info.setSingleLine(true);
        info.setEllipsize(android.text.TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams il=new LinearLayout.LayoutParams(0,dp(26),1);
        il.setMargins(dp(8),0,0,0);
        line.addView(info,il);
        parent.addView(line);
        final HistoryRow chosen=fill;
        final String detailKey=tradeEvidenceKey(chosen);
        final boolean opened=expandedTradeEvidenceKeys.contains(detailKey);
        Button detail=button(opened?"상세 접기  ▴":"체결 상세  ▾",false,()->{
            if(!expandedTradeEvidenceKeys.remove(detailKey)){
                expandedTradeEvidenceKeys.add(detailKey);
                tradeEvidenceCache.remove(detailKey);
                queryTradeHistoryEvidence(java.util.Collections.singletonList(chosen));
            }
            render();
        });
        detail.setTextSize(11);
        LinearLayout.LayoutParams dl=new LinearLayout.LayoutParams(-1,dp(32));
        dl.setMargins(0,dp(3),0,0);
        parent.addView(detail,dl);
        if(opened)renderExecutionEvidenceStrip(parent,chosen);
    }

    private void renderList(String title,JSONArray a,String kind){
        boolean marketWide="positions".equals(kind)||"pending".equals(kind)||
            "executions".equals(kind);
        java.util.List<HistoryRow> history=marketWide?
            new java.util.ArrayList<>(selectedHistory(kind)):null;
        if("ma".equals(strategy)&&"executions".equals(kind)&&showLegacyMaArchive)
            history=legacyMaRows("executions");
        if("pending".equals(kind)&&history!=null){
            java.util.ArrayList<HistoryRow> visible=new java.util.ArrayList<>();
            for(HistoryRow item:history)if(!strategyStopped(strategy,item.frame))visible.add(item);
            history=visible;
        }
        final java.util.List<HistoryRow> fullHistory=marketWide?new java.util.ArrayList<>(history):null;
        String tableId="list/"+market+"/"+strategy+"/"+kind;
        ColumnQueryV036 query=tableQuery(tableId,
            "name","strategy","side","when","buy","current","price",
            "qty","pnl","reason","score","status");
        if(marketWide)filterAndSortHistory(history,query,
            item->historyColumnValues(item,kind));
        // Execution history: one card per unique trade id (its buy and sell together), newest activity first.
        final boolean grouped="executions".equals(kind)&&marketWide;
        final java.util.ArrayList<TradeGroup> tradeGroups=grouped?groupExecutions(fullHistory,history):null;
        int total=grouped?tradeGroups.size():marketWide?history.size():a.length();
        LinearLayout header=new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        if(marketWide)header.addView(historyFilterButton(),
            new LinearLayout.LayoutParams(dp(116),dp(42)));
        TextView h=text(title+" · "+total+(grouped?"거래":"건"),18);
        h.setTypeface(null,Typeface.BOLD);
        h.setSingleLine(true);
        h.setEllipsize(android.text.TextUtils.TruncateAt.END);
        header.addView(h,new LinearLayout.LayoutParams(0,dp(43),1));
        if("ma".equals(strategy)&&"executions".equals(kind)){
            Button older=legacyMaButton();
            older.setTextSize(11);
            header.addView(older,new LinearLayout.LayoutParams(dp(82),dp(38)));
        }
        Button arrange=button("정렬·필터",false,()->
            tableOptionsDialog(tableId,query,this::render));
        arrange.setTextSize(11);
        LinearLayout.LayoutParams flp=new LinearLayout.LayoutParams(dp(83),dp(38));
        flp.setMargins(dp(3),0,dp(3),0);
        header.addView(arrange,flp);
        if("positions".equals(kind)){
            Button policyButton=button("정책이력",false,()->{
                page="policyHistory";persistNavigation();render();
            });
            policyButton.setTextSize(13);
            header.addView(policyButton,new LinearLayout.LayoutParams(dp(92),dp(39)));
        }
        content.addView(header,new LinearLayout.LayoutParams(-1,dp(45)));
        if(total==0){
            empty(uiSnapshot.totals.isEmpty()?"원장 화면 사전로딩 중":"선택한 목록에 기록 없음");
            if("coin".equals(market)&&"ma".equals(strategy)&&("pending".equals(kind)||"positions".equals(kind))){
                // 1.8.0 (owner): why the coin MA has no buy-wait / holding, written where the list is empty
                try{
                    JSONObject lr=copyCache().optJSONObject("local_records");
                    JSONObject ma=lr==null?null:lr.optJSONObject("coin");
                    ma=ma==null?null:ma.optJSONObject("ma");
                    JSONObject ws=ma==null?null:ma.optJSONObject("wait_status");
                    String why=ws==null?"":ws.optString("text","");
                    if(!why.isEmpty()){
                        TextView w=text(why,12);w.setTextColor(Color.rgb(181,202,221));w.setPadding(dp(8),0,dp(8),dp(10));
                        content.addView(w,new LinearLayout.LayoutParams(-1,-2));
                    }
                }catch(Exception ignored){}
            }
            return;
        }
        int first=historyStart(kind,total),last=HistoryPager.end(first,total);
        addHistoryPager(kind,total);
        for(int i=first;i<last;i++){
            if(grouped){
                LinearLayout groupCard=buildTradeGroupCard(tradeGroups.get(i));
                LinearLayout.LayoutParams groupLp=new LinearLayout.LayoutParams(-1,-2);
                groupLp.setMargins(0,0,0,dp(6));
                content.addView(groupCard,groupLp);
                continue;
            }
            HistoryRow item=marketWide?history.get(i):null;
            JSONObject r=marketWide?item.row:a.optJSONObject(i);
            if(r==null)continue;
            String source=marketWide?item.source:strategy;
            if("positions".equals(kind)){
                double holdPnl=tradePnL(r,kind);
                LinearLayout holdCard=buildHoldingCard(r,market,source,holdPnl,
                    tradeReturnPct(r,kind,holdPnl),IntegratedPalette.strategy(market,source),true);
                LinearLayout.LayoutParams holdLp=new LinearLayout.LayoutParams(-1,-2);
                holdLp.setMargins(0,0,0,dp(6));
                content.addView(holdCard,holdLp);
                continue;
            }
            double price=positionBuyPrice(r);
            double current=positionMark(r);
            double qty=usefulNumber(r,"qty","quantity","holding_qty");
            double profit=tradePnL(r,kind);
            double rate=tradeReturnPct(r,kind,profit);
            String side="executions".equals(kind)?tradeSideOf(r):
                "pending".equals(kind)?
                    (r.optBoolean("ledger_is_virtual_only",false)?"가상체결":"대기"):
                    holdingFrameBadge(r,source);
            boolean isSell="매도".equals(side),isBuy="매수".equals(side);
            int chipBg=isSell?Color.rgb(79,34,46):
                isBuy?Color.rgb(28,72,67):
                "positions".equals(kind)?Color.rgb(37,55,88):Color.rgb(68,59,34);
            int chipText=isSell?Color.rgb(255,174,188):
                isBuy?Color.rgb(118,245,208):
                "positions".equals(kind)?Color.rgb(154,199,255):Color.rgb(255,215,137);
            LinearLayout panel=card();
            panel.setPadding(dp(12),dp(10),dp(12),dp(10));
            LinearLayout top=new LinearLayout(this);
            top.setOrientation(LinearLayout.HORIZONTAL);
            top.setGravity(Gravity.CENTER_VERTICAL);
            TextView badge=tradeStage(side,chipBg,chipText);
            top.addView(badge,new LinearLayout.LayoutParams(dp(64),dp(36)));
            TextView symbol=text("positions".equals(kind)?nameOf(r)+btcTag(r):
                nameOf(r)+btcTag(r)+" · "+
                HistorySelection.strategyTag(source,marketWide?item.frame:timeFrameOf(r))+
                (isTrendRow(r)?" · 마켓트렌드":""),16);
            symbol.setTypeface(null,Typeface.BOLD);
            symbol.setSingleLine(true);
            symbol.setEllipsize(android.text.TextUtils.TruncateAt.END);
            bindSymbolFourTap(symbol,r,market);
            LinearLayout.LayoutParams sym=new LinearLayout.LayoutParams(0,dp(36),1);
            sym.setMargins(dp(8),0,dp(8),0);
            top.addView(symbol,sym);
            String value=finite(profit)?money(profit)+(finite(rate)?" ("+signedPct(rate)+")":""):
                finite(rate)?signedPct(rate):"—";
            TextView net=text(value,19);
            net.setTypeface(null,Typeface.BOLD);
            net.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
            if(finite(profit))paintProfit(net,profit);
            else if(finite(rate))paintProfit(net,rate);
            else net.setTextColor(PremiumUi.MUTED);
            int screenDp=getResources().getConfiguration().screenWidthDp;
            if(screenDp<520){
                // Portrait phones cannot fit the symbol and a signed P/L
                // amount PLUS percent in the same fixed-width horizontal
                // row. The prior END gravity cut digits from the LEFT.
                // Use a full-width, wrap-content second line instead.
                panel.addView(top,new LinearLayout.LayoutParams(-1,dp(38)));
                if(finite(profit)&&finite(rate))
                    net.setText(money(profit)+"   ("+signedPct(rate)+")");
                net.setSingleLine(false);
                net.setHorizontallyScrolling(false);
                net.setEllipsize(null);
                net.setMaxLines(2);
                net.setTextSize(17);
                net.setPadding(0,0,dp(3),dp(3));
                panel.addView(net,new LinearLayout.LayoutParams(-1,-2));
            }else{
                net.setSingleLine(true);
                autoSingle(net,13,19);
                int netWidth=Math.max(142,Math.min(210,(screenDp-58)*34/100));
                top.addView(net,new LinearLayout.LayoutParams(dp(netWidth),dp(38)));
                panel.addView(top,new LinearLayout.LayoutParams(-1,dp(38)));
            }

            TextView fastAmount=null;
            LinearLayout figures=new LinearLayout(this);
            figures.setOrientation(LinearLayout.HORIZONTAL);
            figures.setPadding(0,dp(7),0,dp(3));
            if("positions".equals(kind)){
                tradeMetricTile(figures,"매수가",finite(price)?WonFormat.price(price):"—",true);
                String quoteStatus=r.optString("stock_quote_status","");
                String quoteLabel=isStockPosition(r)&&"LAST_LEDGER".equals(quoteStatus)
                    ?"저장 평가가":"현재가";
                fastAmount=tradeMetricTile(figures,quoteLabel,
                    finite(current)&&current>0?WonFormat.price(current):"가격 조회 중",true);
                tradeMetricTile(figures,"보유수량",finite(qty)?number(qty):"—",false);
                tradeMetricTile(figures,"1차 수익목표",stockAtFirstTargetDisplay(r,source),false);
            }else if("pending".equals(kind)){
                tradeMetricTile(figures,"점수",formatMaybeNumber(r,"score","signal_score"),true);
                // 0.3.2 (#147): supply-demand shows its D+1 buy price (D close x (1 + EWY)) or why it is not known yet.
                String waitPrice=formatMaybePrice(r,"limit_price","gmo_buy_ceiling","entry_price","price");
                if("미기록".equals(waitPrice)&&!r.optString("gmo_buy_wait_label","").isEmpty())
                    waitPrice=r.optString("gmo_buy_wait_label","");
                tradeMetricTile(figures,"매수대기",waitPrice,true);
                tradeMetricTile(figures,"목표가",formatMaybePrice(r,"first_target","target","target_price"),false);
                tradeMetricTile(figures,"상태",r.optString("status_label",r.optString("status",r.optString("state","확인 중"))),false);   // 0.9.8: readable label of a MarketTrend watch
            }else if(isSell){
                double buyPerShare=usefulNumber(r,"buy_price","entry_price");
                tradeMetricTile(figures,"매수가",finite(buyPerShare)?WonFormat.price(buyPerShare):"미기록",true);
                tradeMetricTile(figures,"매수금액",formatMaybeMoney(r,"buy_amount"),true);
                tradeMetricTile(figures,"매도가",formatMaybePrice(r,"price","fill_price"),false);
                tradeMetricTile(figures,"매도량",formatMaybeNumber(r,"sell_qty","qty","fill_qty"),false);
            }else{
                tradeMetricTile(figures,"매수가",formatMaybePrice(r,"price","fill_price"),true);
                tradeMetricTile(figures,"매수금액",formatMaybeMoney(r,"buy_amount"),true);
                tradeMetricTile(figures,"매수수량",formatMaybeNumber(r,"qty","fill_qty"),false);
                tradeMetricTile(figures,"수수료",formatMaybeMoney(r,"fees","fee"),false);
            }
            panel.addView(figures,new LinearLayout.LayoutParams(-1,dp(64)));
            if("positions".equals(kind)&&"stock".equals(market)){
                TextView brokerage=text(brokerSellStatusForHolding(r),10);
                brokerage.setTextColor(PremiumUi.MUTED);
                brokerage.setMaxLines(3);
                brokerage.setPadding(0,dp(2),0,dp(6));
                panel.addView(brokerage,new LinearLayout.LayoutParams(-1,-2));
            }
            if("positions".equals(kind)&&fastAmount!=null){
                TextView origin=text("실시간 가격 재확인 중 · 원장 손익은 별도 갱신",10);
                origin.setTextColor(PremiumUi.MUTED);
                origin.setMaxLines(2);
                panel.addView(origin,new LinearLayout.LayoutParams(-1,-2));
                bindFastVisiblePrice(r,isStockPosition(r)?"stock":"coin",
                    fastAmount,origin,"","");
            }else if("pending".equals(kind)){
                TextView watched=text("관측 현재가 조회 중",12);
                watched.setTextColor(PremiumUi.TEXT);
                TextView observed=quoteDot();
                LinearLayout watchRow=new LinearLayout(this);
                watchRow.setGravity(Gravity.CENTER_VERTICAL);
                watchRow.addView(watched);
                LinearLayout.LayoutParams dotLp=new LinearLayout.LayoutParams(dp(16),dp(16));
                dotLp.setMargins(dp(6),0,0,0);
                watchRow.addView(observed,dotLp);
                panel.addView(watchRow);
                bindFastVisiblePrice(r,market,watched,observed,
                    "관측 현재가 ","");
                if("stock".equals(market)&&("gmo".equals(source)||r.optBoolean("gmo",false)||!r.optString("preplan_status","").isEmpty())){   // 1.4.6: every supply-demand row, also before its plan exists (evening, pre-open)
                    // 1.4.5 (owner 2026-12-08): supply-demand buy-wait row: why it waits, and a button that buys NOW when the current price allows
                    TextView why1=text(r.optString("status",""),11);
                    why1.setTextColor(PremiumUi.MUTED);why1.setMaxLines(3);
                    LinearLayout.LayoutParams whyLp1=new LinearLayout.LayoutParams(-1,-2);
                    whyLp1.setMargins(0,dp(4),0,0);
                    panel.addView(why1,whyLp1);
                    final String buyCode=r.optString("code","");
                    final String buyName=nameOf(r);
                    Button buyNow=button("즉시매수",true,()->requestGmoImmediateBuy(buyCode,buyName));
                    buyNow.setTextSize(14);
                    LinearLayout.LayoutParams buyLp=new LinearLayout.LayoutParams(-1,dp(44));
                    buyLp.setMargins(0,dp(6),0,dp(2));
                    panel.addView(buyNow,buyLp);
                }
            }
            // A diverging geometric bar is an exact two-value comparison.
            // It does not pretend the app knows the intervening price path.
            if(("positions".equals(kind)||isSell)&&finite(rate)){
                TradeGeometryView pathView=new TradeGeometryView(this,rate,true);
                panel.addView(pathView,new LinearLayout.LayoutParams(-1,dp(24)));
            }
            if(!"executions".equals(kind)){
            String time=fillTimeOf(r,kind,source);
            String phaseLine=referenceTimelineOf(r,source);
            String maPhase=r.optString("ma_v061_kind_label","");
            if("positions".equals(kind) && !maPhase.isEmpty()){
                maPhase+=" · "+r.optString("ma_v061_stage_label","");
                if("TURNPOINT".equals(r.optString("ma_v061_kind","")))
                    maPhase+=" · 1차 +"+r.optString("ma_v061_first_target_pct","")+"%";
            }
            TextView when=text(("executions".equals(kind)?"체결  "+time:
                "positions".equals(kind)?"매수  "+time:"접수  "+time)+
                "\n"+phaseLine+(maPhase.isEmpty()?"":"\n"+maPhase),12);
            when.setTextColor(Color.rgb(151,175,198));when.setMaxLines(5);
            TextView scenario=null;
            if("positions".equals(kind)){
                scenario=text(scenarioSummary(r),12);
                scenario.setTextColor(Color.rgb(127,208,184));
                scenario.setMaxLines(4);
                LinearLayout actions=new LinearLayout(this);
                actions.setOrientation(LinearLayout.HORIZONTAL);
                Button sell=button("강제매도",false,()->showManualSellInfo(r,source));
                sell.setTextSize(12);
                actions.addView(sell,new LinearLayout.LayoutParams(0,dp(35),1));
                Button policy=button("정책이력",false,()->{
                    openPolicyForPosition(r,source);
                });
                policy.setTextSize(12);
                LinearLayout.LayoutParams pl=new LinearLayout.LayoutParams(0,dp(35),1);
                pl.setMargins(dp(6),0,0,0);
                actions.addView(policy,pl);
                panel.addView(actions);
            }
            String action="executions".equals(kind)?tradeSideOf(r):
                "positions".equals(kind)||"pending".equals(kind)?"매수":"판단";
            String actualReason=tradeReasonOf(r,action);
            if("pending".equals(kind)&&!r.optString("gmo_buy_rule","").isEmpty())
                actualReason=r.optString("gmo_buy_rule","")+"\n"+actualReason;
            if("executions".equals(kind)){
                String verified=readTradeEvidence(item)
                    .optString("verified_trade_basis","");
                if(!verified.isEmpty())actualReason=verified;
            }
            if("positions".equals(kind)){
                String recorded=r.optString("buy_reason_source","");
                if(recorded.isEmpty() && 
                    actualReason.equals("원장에 매수 사유가 기록되지 않음"))
                    actualReason="매수체결 근거 미연결 · 원본 BUY 체결 확인 필요";
                else if(!recorded.isEmpty())
                    actualReason="매수체결 근거 · "+actualReason;
                String originalSignal=r.optString("buy_signal_reason","").trim();
                if(!originalSignal.isEmpty()){
                    String readable=trendWord(r,TradeExplanation.shortReason(originalSignal,"매수"));
                    if(readable.startsWith("원본 판단코드 확인 필요"))
                        readable="원본 신호코드 "+(originalSignal.length()>90?
                            originalSignal.substring(0,87)+"…":originalSignal);
                    actualReason+="\n신호선정 근거 · "+readable;
                }
            }
            TextView why=text(actualReason,12);
            why.setTextColor(Color.rgb(181,202,221));why.setMaxLines(6);
            // Reuse the full card width for timestamp / sell scenario / reason.
            LinearLayout listFooterColumns=new LinearLayout(this);
            boolean wideList=getResources().getConfiguration().screenWidthDp>=700;
            listFooterColumns.setOrientation(wideList?
                LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
            listFooterColumns.setPadding(0,dp(5),0,0);
            listFooterColumns.addView(when,new LinearLayout.LayoutParams(
                wideList?0:-1,-2,wideList?1.4f:0f));
            if(scenario!=null){
                LinearLayout.LayoutParams statusLp=new LinearLayout.LayoutParams(
                    wideList?0:-1,-2,wideList?1.7f:0f);
                if(wideList)statusLp.setMargins(dp(10),0,0,0);
                listFooterColumns.addView(scenario,statusLp);
            }
            LinearLayout.LayoutParams whyLp=new LinearLayout.LayoutParams(
                wideList?0:-1,-2,wideList?2.0f:0f);
            if(wideList)whyLp.setMargins(dp(10),0,0,0);
            listFooterColumns.addView(why,whyLp);
            panel.addView(listFooterColumns,new LinearLayout.LayoutParams(-1,-2));
            }
            if("executions".equals(kind)&&item!=null){
                final HistoryRow fill=item;
                final String detailKey=tradeEvidenceKey(fill);
                final boolean opened=expandedTradeEvidenceKeys.contains(detailKey);
                Button detail=button(opened?"상세 접기  ▴":"체결 상세 열기  ▾",false,()->{
                    if(!expandedTradeEvidenceKeys.remove(detailKey)){
                        // Every explicit open requests fresh read-only details.
                        // Original executions stay in their SQLite ledger.
                        expandedTradeEvidenceKeys.add(detailKey);
                        tradeEvidenceCache.remove(detailKey);
                        queryTradeHistoryEvidence(
                            java.util.Collections.singletonList(fill));
                    }
                    render();
                });
                detail.setTextSize(12);
                LinearLayout.LayoutParams expandLp=new LinearLayout.LayoutParams(-1,dp(39));
                expandLp.setMargins(0,dp(6),0,dp(2));
                panel.addView(detail,expandLp);
                if(opened){
                    Button refreshEvidence=button("열어둔 거래의 근거 다시 조회",false,()->{
                        // No timer or unseen row prefetch: explicit refresh
                        // rereads ONLY this position's original research DBs.
                        tradeEvidenceCache.remove(detailKey);
                        queryTradeHistoryEvidence(
                            java.util.Collections.singletonList(fill));
                        render();
                    });
                    refreshEvidence.setTextSize(11);
                    panel.addView(refreshEvidence,
                        new LinearLayout.LayoutParams(-1,dp(34)));
                    renderExecutionEvidenceStrip(panel,item);
                }
            }
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.setMargins(0,0,0,dp(6));content.addView(panel,lp);
        }
        addHistoryPager(kind,total);
    }
    /** A holding's policy button must open ONLY that same market/strategy/symbol. */
    private void openPolicyForPosition(JSONObject position,String sourceStrategy){
        String selected=PolicyHistoryScope.symbol(position.optString("code",
            position.optString("market","")));
        if(selected.isEmpty()){
            new AlertDialog.Builder(this).setTitle("정책이력 확인 불가")
                .setMessage("이 보유종목의 원본 코드가 없어 다른 종목 이력을 표시하지 않습니다.")
                .setPositiveButton("닫기",null).show();
            return;
        }
        policyTargetCode=selected;
        policyTargetStrategy=sourceStrategy;
        policyTargetMarket=market;
        page="policyHistory";
        historyContext="";historyOffset=0;
        persistNavigation();render();
    }

    private void showManualSellInfo(JSONObject position,String owner){
        final boolean wholeOnly="swap".equals(owner)||"panic".equals(owner);     // 1.8.0: these accounts hold whole positions
        final String[] quantities=wholeOnly?new String[]{"전량 (100%)"}:new String[]{"전량 (100%)","절반 (50%)","25%"};
        final int[] selected={0};
        String identity=nameOf(position);
        new AlertDialog.Builder(this).setTitle(identity+" · 가상계좌 강제매도")
            .setMessage("실제 수신 시세·호가로만 처리하며 원장에 기록합니다. 실계좌 주문은 실행하지 않습니다.")
            .setSingleChoiceItems(quantities,0,(d,which)->selected[0]=which)
            .setNegativeButton("취소",null)
            .setPositiveButton("매도 실행",(d,w)->{
                int percent=selected[0]==0?100:selected[0]==1?50:25;
                requestManualPaperSell(position,owner,percent);
            }).show();
    }

    private void requestManualPaperSell(JSONObject position,String owner,int percent){
        String code=position.optString("code",position.optString("market",""));
        String qty=position.optString("qty",position.optString("quantity",""));
        int id=position.optInt("id",-1);
        if(code.isEmpty()||qty.isEmpty()||(!"gmo".equals(owner)&&id<0)){
            new AlertDialog.Builder(this).setTitle("강제매도 확인 불가")
                .setMessage("종목·보유수량·원장 ID를 확인할 수 없습니다.")
                .setPositiveButton("확인",null).show();
            return;
        }
        final String requestId=java.util.UUID.randomUUID().toString();
        try{
            JSONObject request=new JSONObject()
                .put("market",market).put("strategy",owner)
                .put("code",code).put("position_id",id)
                .put("expected_qty",qty).put("percent",percent)
                .put("request_id",requestId).put("user_confirmed",true);
            Intent action=new Intent(this,UnifiedTradingService.class);
            action.setAction(UnifiedTradingService.MANUAL_PAPER_SELL);
            action.putExtra("request",request.toString());
            if(Build.VERSION.SDK_INT>=26)startForegroundService(action);
            else startService(action);
            main.postDelayed(()->showManualPaperResult(requestId,0),1100);
        }catch(Exception e){
            new RuntimeCrashStore(this).add("paper_manual_sell_request",e);
            new AlertDialog.Builder(this).setTitle("매도 요청 실패")
                .setMessage(e.getClass().getSimpleName())
                .setPositiveButton("확인",null).show();
        }
    }

    private void showManualPaperResult(String requestId,int attempt){
        if(isFinishing()||isDestroyed())return;
        JSONObject result=null;
        try{
            String raw=getSharedPreferences("artitrade_manual_sale_v085",MODE_PRIVATE)
                .getString("result_"+requestId,"{}");
            result=new JSONObject(raw);
        }catch(Exception e){new RuntimeCrashStore(this).add("paper_sell_result_read",e);}
        boolean match=result!=null&&requestId.equals(result.optString("request_id",""));
        String state=match?result.optString("status",""):"";
        boolean pending="MANUAL_SELL_PENDING".equals(state)||
            "MANUAL_SELL_RUNNING".equals(state);
        if(!match||pending){
            if(attempt<12){
                main.postDelayed(()->showManualPaperResult(requestId,attempt+1),1300);
                return;
            }
            String stage=match?result.optString("stage",""):"RESULT_NOT_STORED";
            String detail="요청 ID: "+requestId+
                "\n처리 단계: "+(stage.isEmpty()?"확인 불가":stage)+
                "\n매도 실행 결과를 아직 확인하지 못했습니다. 거래 원장의 SELL 체결을 대조하기 전에는 재주문하지 않습니다.";
            new AlertDialog.Builder(this).setTitle("강제매도 처리 지연")
                .setMessage(detail)
                .setNegativeButton("닫기",null)
                .setPositiveButton("매도 요청 상태 다시 확인",
                    (dialog,which)->showManualPaperResult(requestId,0)).show();
            return;
        }
        boolean ok=result.optBoolean("ok",false);
        boolean awaitingFill=ok&&state.startsWith("PENDING");
        boolean partial=ok&&state.startsWith("PARTIAL");
        String title=!ok?"강제매도 실패":awaitingFill?"강제매도 접수":
            partial?"강제매도 부분체결":"강제매도 체결 확인";
        String detail;
        if(!ok){
            detail="원인: "+result.optString("error","UNKNOWN")+
                "\n상세: "+result.optString("detail",result.optString("message",""))+
                "\n요청 ID: "+requestId;
        }else if(awaitingFill){
            detail="매도 의도만 접수되었습니다. 체결 근거가 아직 기록되지 않아 실현손익에 반영하지 않습니다."+
                "\n주문 ID: "+result.optString("order_id","미기록")+
                "\n요청 ID: "+requestId;
        }else if(partial){
            detail="가상계좌 원장에 확인된 수량만 부분매도 기록되었습니다."+
                "\n체결수량: "+result.optString("qty","조회 필요")+
                "\n체결가격: "+result.optString("price","조회 필요")+
                "\n미체결 수량은 원장과 대조 후 확인하십시오. 이 요청 ID로 자동 재주문하지 않습니다."+
                "\n요청 ID: "+requestId;
        }else{
            detail="가상계좌 원장에 매도 체결이 기록되었습니다."+
                "\n체결수량: "+result.optString("qty","조회 필요")+
                "\n체결가격: "+result.optString("price","조회 필요")+
                "\n요청 ID: "+requestId;
        }
        new AlertDialog.Builder(this).setTitle(title).setMessage(detail)
            .setPositiveButton("확인",null).show();
        refresh(false);
    }
    private void policyHistoryCell(LinearLayout row,String content,float weight,
                                    int color,boolean header){
        TextView cell=text(content,header?12:12);
        cell.setTextColor(color);
        cell.setGravity(Gravity.CENTER_VERTICAL|Gravity.LEFT);
        cell.setPadding(dp(8),dp(3),dp(5),dp(3));
        cell.setMaxLines(header?2:4);
        cell.setEllipsize(android.text.TextUtils.TruncateAt.END);
        if(header)cell.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        row.addView(cell,new LinearLayout.LayoutParams(0,-1,weight));
    }

    private void renderPolicyHistory(){
        boolean scoped=!policyTargetCode.isEmpty()&&market.equals(policyTargetMarket);
        String scopeStrategy=scoped?policyTargetStrategy:"all";
        String key=market+"/"+scopeStrategy+"/executions/all";
        java.util.List<HistoryRow> src=uiSnapshot.histories.get(key);
        if(src==null)src=java.util.Collections.emptyList();
        java.util.ArrayList<HistoryRow> entries=new java.util.ArrayList<>();
        for(HistoryRow item:src){
            JSONObject row=item.row;if(row==null)continue;
            String rowCode=row.optString("code",row.optString("market",""));
            if(!scoped||PolicyHistoryScope.matches(policyTargetMarket,
                policyTargetStrategy,policyTargetCode,market,item.source,rowCode))
                entries.add(item);
        }
        String id="policy/"+market+"/"+scopeStrategy;
        ColumnQueryV036 query=tableQuery(id,"identity","side","reason","when",
            "price","qty","pnl","position_id","ai_sources",
            "ai_factors","post_sale_peak","post_sale_pct","post_sale_state");
        File root=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
        java.util.NavigableMap<Long,Double> marketScores=
            MarketResearchScoreLookup.scoreTimeline(root,market);
        final Map<HistoryRow,Map<String,String>> cached=new HashMap<>();
        for(HistoryRow item:entries){
            JSONObject record=item.row;
            Map<String,String> values=new HashMap<>();
            values.put("identity",nameOf(record)+"\n"+
                HistorySelection.strategyTag(item.source,item.frame));
            values.put("side",tradeSideOf(record));
            values.put("reason",tradeReasonOf(record,tradeSideOf(record)));
            values.put("when",fillTimeOf(record,"executions",item.source));
            values.put("reference",referenceTimelineOf(record,item.source));
            Double recorded=MarketResearchScoreLookup.atTime(marketScores,item.at);
            values.put("score",recorded==null?"미기록":
                String.format(Locale.KOREA,"%+.1f",recorded));
            JSONObject evidence=readTradeEvidence(item);
            values.put("price",formatMaybeMoney(record,"price","fill_price"));
            values.put("qty",formatMaybeNumber(record,"qty","fill_qty"));
            double pnl=tradePnL(record,"executions");
            values.put("pnl",finite(pnl)?money(pnl):"미기록");
            values.put("position_id",record.optString("position_id","미기록"));
            values.put("ai_sources",evidenceValue(evidence,"ai_source_count","개"));
            values.put("ai_factors",evidenceValue(evidence,"ai_factor_count","개"));
            values.put("post_sale_peak",evidence.has("post_sale_peak")?
                money(evidence.optDouble("post_sale_peak")):"미기록");
            values.put("post_sale_pct",evidencePercent3(evidence,
                "post_sale_peak_pct_from_buy"));
            values.put("post_sale_state",evidenceValue(evidence,"post_sale_state",""));
            cached.put(item,values);
        }
        filterAndSortHistory(entries,query,cached::get);
        LinearLayout titleRow=new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView heading=text(scoped?policyTargetCode+" · 정책이력":
            ("stock".equals(market)?"주식":"코인")+" · 정책이력",19);
        heading.setTypeface(null,Typeface.BOLD);
        titleRow.addView(heading,new LinearLayout.LayoutParams(0,dp(41),1));
        Button prefs=button("열 · 필터",false,()->
            tableOptionsDialog(id,query,this::render));
        prefs.setTextSize(11);
        titleRow.addView(prefs,new LinearLayout.LayoutParams(dp(89),dp(36)));
        if(scoped){
            Button all=button("전체",false,()->{
                policyTargetCode="";policyTargetMarket="";policyTargetStrategy="";
                historyContext="";historyOffset=0;render();
            });
            all.setTextSize(11);
            LinearLayout.LayoutParams ap=new LinearLayout.LayoutParams(dp(51),dp(36));
            ap.setMargins(dp(5),0,0,0);titleRow.addView(all,ap);
        }
        content.addView(titleRow,new LinearLayout.LayoutParams(-1,dp(44)));
        if(!entries.isEmpty()){
            int pageFirst=Math.min(historyStart("policyHistory",entries.size()),entries.size());
            int pageLast=HistoryPager.end(pageFirst,entries.size());
            queryTradeHistoryEvidence(entries.subList(pageFirst,pageLast));
        }
        if(entries.isEmpty()){
            empty(scoped?"해당 종목의 기록 없음 / 적용한 필터 확인":
                "조건에 맞는 실제 체결 기록 없음");
            return;
        }
        HorizontalScrollView wideTable=new HorizontalScrollView(this);
        wideTable.setFillViewport(true);
        wideTable.setHorizontalScrollBarEnabled(true);
        LinearLayout tableBody=new LinearLayout(this);
        tableBody.setOrientation(LinearLayout.VERTICAL);
        int tableWidth=Math.max(1240,query.visibleColumns().size()*146);
        wideTable.addView(tableBody,
            new HorizontalScrollView.LayoutParams(dp(tableWidth),-2));
        LinearLayout headings=new LinearLayout(this);
        headings.setOrientation(LinearLayout.HORIZONTAL);
        headings.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,7));
        Runnable redraw=this::render;
        for(String column:query.visibleColumns()){
            String label="identity".equals(column)?"종목명":
                "side".equals(column)?"매수 / 매도":
                "reason".equals(column)?"판단 근거":
                "when".equals(column)?"체결 시점":
                "reference".equals(column)?("trend".equals(strategy)?"전환봉 발생 / 매수일":"기준봉 발생 / D일 / 매수일"):
                "score".equals(column)?"당시 시장점수":
                "price".equals(column)?"체결가":
                "qty".equals(column)?"체결수량":
                "pnl".equals(column)?"순손익":
                "position_id".equals(column)?"포지션 ID":
                "ai_sources".equals(column)?"AI 연계출처":
                "ai_factors".equals(column)?"AI 검증요인":
                "post_sale_peak".equals(column)?"매도후 고가":
                "post_sale_pct".equals(column)?"매수가 대비 고가%":
                "post_sale_state".equals(column)?"관측상태":column;
            tableHeaderCell(headings,label,column,
                policyColumnWeight(column),id,query,redraw);
        }
        tableBody.addView(headings,new LinearLayout.LayoutParams(-1,dp(47)));
        int first=historyStart("policyHistory",entries.size());
        int last=HistoryPager.end(first,entries.size());
        addHistoryPager("policyHistory",entries.size());
        for(int i=first;i<last;i++){
            HistoryRow item=entries.get(i);
            Map<String,String> values=cached.get(item);
            if(values==null)continue;
            LinearLayout row=new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setBackground(bg(i%2==0?PremiumUi.SURFACE:
                PremiumUi.SURFACE_HIGH,PremiumUi.LINE,5));
            for(String field:query.visibleColumns()){
                String val=values.getOrDefault(field,"미기록");
                int color="side".equals(field)?
                    "매수".equals(val)?Color.rgb(113,222,181):
                    "매도".equals(val)?Color.rgb(255,156,167):PremiumUi.MUTED:
                    "score".equals(field)?Color.rgb(145,213,246):
                    Color.rgb(190,209,226);
                String textValue="score".equals(field)&&!"미기록".equals(val)
                    ?val+" / ±100":val;
                policyHistoryCell(row,textValue,policyColumnWeight(field),color,false);
            }
            LinearLayout.LayoutParams rp=new LinearLayout.LayoutParams(-1,dp(79));
            rp.setMargins(0,dp(3),0,0);
            tableBody.addView(row,rp);
        }
        content.addView(wideTable,new LinearLayout.LayoutParams(-1,-2));
        addHistoryPager("policyHistory",entries.size());
    }

    private float policyColumnWeight(String key){
        switch(key){
            case "identity":return 1.5f;
            case "side":return 0.85f;
            case "reason":return 2.6f;
            case "when":return 1.75f;
            case "score":return 1.05f;
            default:return 1f;
        }
    }

    private void zipPut(ZipOutputStream zip,String name,String text)throws Exception{
        ZipEntry e=new ZipEntry(name);zip.putNextEntry(e);
        zip.write((text==null?"":text).getBytes(StandardCharsets.UTF_8));zip.closeEntry();
    }

    /** Progress state also survives closing/reopening the right drawer. */
    private void exportStage(String kind,String stageKey,String stage,int percent,
                             String detail,boolean active,boolean failed){
        if(!"errors".equals(kind)&&!"research".equals(kind))return;
        try{
            JSONObject current=drawerExportProgress(kind);
            long started=current.optLong("started_ms",0L);
            if("PREPARE".equals(stageKey)||started<=0)started=System.currentTimeMillis();
            JSONObject state=new JSONObject()
                .put("export_progress_v076",true).put("stage_key",stageKey)
                .put("stage",stage).put("percent",Math.max(0,Math.min(100,percent)))
                .put("detail",detail==null?"":detail)
                .put("started_ms",started).put("active",active)
                .put("complete",!active&&!failed&&"DONE".equals(stageKey))
                .put("failed",failed?1:0);
            getSharedPreferences(EXPORT_PROGRESS_PREF,MODE_PRIVATE).edit()
                .putString(kind,state.toString()).apply();
            main.post(this::refreshOpenDrawerProgress);
        }catch(Exception e){
            new RuntimeCrashStore(this).add("v076_export_stage",e);
        }
    }

    /** User chooses a SAF folder; no automatic email, upload or scheduled action. */
    private void requestFullLedgerBackup(){
        if(fullExportRunning.get()){
            new AlertDialog.Builder(this).setTitle("원장 백업 진행 중")
                .setMessage("동일한 원장을 중복 생성하지 않습니다.")
                .setPositiveButton("확인",null).show();
            return;
        }
        // Owner rule 2026-11-20: no exported ZIP may reach 30 MB, so the whole-ledger
        // backup is written as split parts into a chosen folder, never one big ZIP.
        pendingFullLedgerBackup=true;
        getSharedPreferences("artitrade_picker_scope_v088",MODE_PRIVATE).edit()
            .putBoolean("ledger_backup",true).commit();
        exportStage("research","SELECT_DIR","저장 폴더 선택",0,
            "선택한 폴더에 29MB 이하 ZIP 파트로 전체 원장 저장",true,false);
        Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION|
            Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(picker,REQUEST_EXPORT_FULL_LEDGER);
    }
    private boolean pendingFullLedgerBackup=false;

    // ---- 1.8.3: import of a whole-ledger backup into a FRESH install (the S21+ -> PC emulator move) -------------------------------------------
    private void requestLedgerImport(){
        new AlertDialog.Builder(this).setTitle("원장 가져오기")
            .setMessage("다른 기기에서 만든 '전체 원장 백업' 폴더(…_LEDGER_BACKUP_…_PART_001_OF_…zip 전체)를 고르면 이 앱의 원장으로 가져옵니다.\n\n"+
                "이 앱에 매매 기록이 이미 있으면 덮어쓰지 않고 중단합니다. 가져온 뒤 앱이 다시 시작되고, 키움·업비트 키는 다시 입력해야 합니다.")
            .setNegativeButton("취소",null)
            .setPositiveButton("폴더 선택",(d,w)->{
                Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivityForResult(picker,REQUEST_IMPORT_LEDGER);
            }).show();
    }

    private void runLedgerImport(Uri tree){runLedgerImport(tree,false);}

    private void runLedgerImport(final Uri tree,final boolean replaceExisting){runLedgerImport(tree,replaceExisting,false);}

    /** gmoOnly (1.8.9): only the 수급매매 account of the backup is put into the live ledger; every other record of this install stays. */
    private void runLedgerImport(final Uri tree,final boolean replaceExisting,final boolean gmoOnly){
        final android.app.ProgressDialog[] wait=new android.app.ProgressDialog[1];
        try{wait[0]=android.app.ProgressDialog.show(this,"원장 가져오기","백업 파트를 복사하고 검증하는 중입니다 (수 분)…",true,false);}catch(Throwable ignored){}
        io.execute(()->{
            String reason="IMPORT_ERROR",detail="";boolean ok=false;String info="";
            try{
                File stage=new File(getCacheDir(),"ledger_import");
                deleteTree(stage);stage.mkdirs();
                Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
                int copied=0;
                try(android.database.Cursor c=getContentResolver().query(children,new String[]{DocumentsContract.Document.COLUMN_DOCUMENT_ID,DocumentsContract.Document.COLUMN_DISPLAY_NAME},null,null,null)){
                    while(c!=null&&c.moveToNext()){
                        String name=c.getString(1);
                        if(name==null||!name.endsWith(".zip")||!name.contains("_LEDGER_BACKUP_")||name.contains("/")||name.contains(".."))continue;
                        Uri doc=DocumentsContract.buildDocumentUriUsingTree(tree,c.getString(0));
                        try(InputStream in=getContentResolver().openInputStream(doc);java.io.FileOutputStream out=new java.io.FileOutputStream(new File(stage,name))){
                            byte[] buf=new byte[1<<16];int n;
                            while((n=in.read(buf))>0)out.write(buf,0,n);
                        }
                        copied++;
                    }
                }
                if(copied==0){reason="NO_LEDGER_BACKUP_PARTS_IN_FOLDER";}
                else{
                    // the engines must not hold the ledgers while the folder is swapped
                    try{stopService(new Intent(this,UnifiedTradingService.class));}catch(Throwable ignored){}
                    try{Thread.sleep(4000);}catch(InterruptedException ie){Thread.currentThread().interrupt();}
                    if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));
                    String json=gmoOnly
                        ?Python.getInstance().getModule("ledger_import_v183").callAttr("restore_gmo_json",stage.getAbsolutePath(),getFilesDir().getAbsolutePath()).toString()
                        :Python.getInstance().getModule("ledger_import_v183")
                        .callAttr("restore_json",stage.getAbsolutePath(),getFilesDir().getAbsolutePath(),replaceExisting?"1":"").toString();
                    JSONObject r=new JSONObject(json);
                    ok=r.optBoolean("ok",false);reason=r.optString("reason","");detail=r.optString("detail","");
                    if(ok){
                        info=gmoOnly?("수급매매 보유 "+r.optInt("positions")+"건 · 주문 "+r.optInt("orders")+"건 · 체결 "+(r.optInt("fills")+r.optInt("buy_fills"))+"건 복원")
                            :("DB "+r.optInt("databases")+"개 · 체결 "+r.optInt("executions")+"건");
                        if(!gmoOnly)for(String prefs:new String[]{"artitrade_fresh_epoch_applied_v106","artitrade_ledger_guard_v002"})
                            getSharedPreferences(prefs,MODE_PRIVATE).edit().clear().commit();
                        // 1.8.8: the engines of THIS process still hold the old ledger in memory and save it over the imported files
                        // (found in the 12-14 stock export: the 수급매매 state was back to the emulator's empty seed account).
                        // So the process ends the moment the folder is swapped; the result is shown at the next start.
                        getSharedPreferences("artitrade_import_notice",MODE_PRIVATE).edit().putString("info",info).commit();
                        deleteTree(stage);
                        android.os.Process.killProcess(android.os.Process.myPid());
                        return;
                    }
                }
                deleteTree(stage);
            }catch(Throwable e){
                reason="IMPORT_ERROR";detail=e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage());
                try{new RuntimeCrashStore(this).add("ledger_import_v183",e);}catch(Throwable ignored){}
            }
            final boolean fOk=ok;final String fReason=reason,fDetail=detail,fInfo=info;
            main.post(()->{
                try{if(wait[0]!=null)wait[0].dismiss();}catch(Throwable ignored){}
                if(isFinishing())return;
                if(!fOk&&"LIVE_LEDGER_HAS_TRADES_NOT_OVERWRITTEN".equals(fReason)){
                    // 1.8.4: this install already traded (e.g. an emulator that ran for a while): ask, keep the old folder, import
                    new AlertDialog.Builder(this).setTitle("이 앱에 이미 기록이 있습니다")
                        .setNeutralButton("수급매매만 복원(권장)",(d,w)->runLedgerImport(tree,false,true))
                        .setMessage("이 앱에서 새로 생긴 기록이 있습니다.\n\n• 수급매매만 복원(권장): 백업의 수급매매 계좌만 넣고, 나머지 기록은 그대로 둡니다.\n• 보관 후 가져오기: 기존 기록을 보관 폴더(ARTITRADE_PHONE_MAIN_V070.before_import_…)로 옮기고 백업 전체로 바꿉니다.\n\n어느 쪽이든 끝나면 앱이 꺼집니다. 다시 켜세요.")
                        .setNegativeButton("취소",null)
                        .setPositiveButton("보관 후 가져오기",(d,w)->runLedgerImport(tree,true)).show();
                    return;
                }
                new AlertDialog.Builder(this).setTitle(fOk?"원장 가져오기 완료":"원장 가져오기 실패")
                    .setMessage(fOk?(fInfo+"\n앱을 다시 시작합니다. 시작 후 키움·업비트 키를 다시 입력하세요."):(fReason+(fDetail.isEmpty()?"":"\n"+fDetail)))
                    .setCancelable(false)
                    .setPositiveButton("확인",(d,w)->{
                        if(!fOk)return;
                        Intent launch=getPackageManager().getLaunchIntentForPackage(getPackageName());
                        if(launch!=null){launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TASK);startActivity(launch);}
                        main.postDelayed(()->android.os.Process.killProcess(android.os.Process.myPid()),700);
                    }).show();
            });
        });
    }

    private static void deleteTree(File f){
        if(f==null||!f.exists())return;
        File[] kids=f.listFiles();
        if(kids!=null)for(File k:kids)deleteTree(k);
        f.delete();
    }

    private static String hex(byte[] bytes){
        StringBuilder b=new StringBuilder(bytes.length*2);
        for(byte x:bytes)b.append(String.format(Locale.ROOT,"%02x",x&255));
        return b.toString();
    }

    private void fullLedgerExportResult(boolean success,String message,boolean research){
        fullLedgerExportResult(success,message,research,null);
    }
    private void fullLedgerExportResult(boolean success,String message,boolean research,String title){
        getSharedPreferences("artitrade_full_ledger_export_v1",MODE_PRIVATE).edit()
            .putBoolean("ok",success).putString("message",message)
            .putLong("at",System.currentTimeMillis()).apply();
        main.post(()->{
            if(isFinishing()||(Build.VERSION.SDK_INT>=17&&isDestroyed()))return;
            String what=title!=null?title:
                research?"연구자료 전체 추출":"전체 원장 백업";
            new AlertDialog.Builder(this).setTitle(what+(success?" 완료":" 실패"))
                .setMessage(message).setPositiveButton("확인",null).show();
        });
    }
    private void fullLedgerExportResult(boolean success,String message){
        fullLedgerExportResult(success,message,false);
    }

    /** Legacy research button shares the verified multipart SAF-folder path. */
    private void exportResearch(Stats st){
        requestCombinedResearch("coin".equals(market)?"coin":"stock");
    }

    /** Export the original error SQLite/JSON records, not just visible cards.
     * No user credential fields or market orders are created by this export.
     * The existing full-ledger backup verifies the saved ZIP with SHA-256.
     */
    /** Legacy error ZIP button must never produce an oversized single file. */
    private void requestErrorHistoryExport(){
        requestScopedErrorExport("coin".equals(market)?"coin":"stock");
    }

    private File scopedErrorCancelMarker(){
        return new File(getCacheDir(),"artitrade_scoped_error_export_v082.cancel");
    }

    private void cancelScopedErrorExport(){
        Thread worker=scopedErrorWorker;
        if(worker==null||!worker.isAlive()){
            if(pendingScopedErrorScope!=null){
                pendingScopedErrorScope=null;
                getSharedPreferences("artitrade_picker_scope_v088",MODE_PRIVATE)
                    .edit().remove("errors").apply();
                exportStage("errors","CANCELLED","폴더 선택 취소 요청",0,
                    "파일 선택 화면에서 뒤로 가기를 눌러 닫을 수 있습니다.",false,false);
            }else{
                new AlertDialog.Builder(this).setTitle("오류 추출")
                    .setMessage("현재 실행 중인 오류 ZIP 생성 작업이 없습니다.")
                    .setPositiveButton("확인",null).show();
            }
            return;
        }
        errorExportCancelRequested.set(true);
        try{
            File marker=scopedErrorCancelMarker();
            try(java.io.FileOutputStream out=new java.io.FileOutputStream(marker)){
                out.write(1);
                out.flush();
            }
        }catch(IOException error){
            new RuntimeCrashStore(this).add("error_export_cancel_marker",error);
        }
        worker.interrupt();
        // Some Android document providers block inside write(). Close the
        // current output from a separate thread, never on the UI thread.
        final OutputStream stream=scopedErrorOutput;
        if(stream!=null)new Thread(()->{
            try{stream.close();}catch(IOException ignored){}
        },"artitrade-error-export-abort-stream").start();
        exportStage("errors","CANCEL_REQUESTED","오류 추출 중단 요청",0,
            "현재 파일 작업 중단과 임시파일 정리를 진행 중",true,false);
    }

    private void requestScopedErrorExport(String scope){
        if(!("stock".equals(scope)||"coin".equals(scope)||"all".equals(scope)))
            return;
        if(fullExportRunning.get()){
            AlertDialog.Builder notice=new AlertDialog.Builder(this)
                .setTitle("ZIP 추출 작업 진행 중")
                .setMessage("기존 추출이 완료되지 않아 다음 작업이 차단됨. 오류 추출은 수동 취소할 수 있습니다.")
                .setNegativeButton("닫기",null);
            if(scopedErrorWorker!=null&&scopedErrorWorker.isAlive())
                notice.setPositiveButton("오류 추출 취소",(d,w)->cancelScopedErrorExport());
            notice.show();
            return;
        }
        pendingScopedErrorScope=scope;
        // Persist SAF picker scope across screen rotation and process restore.
        getSharedPreferences("artitrade_picker_scope_v088",MODE_PRIVATE).edit()
            .putString("errors",scope).commit();
        exportStage("errors","SELECT_DIR","오류 ZIP 저장 폴더 선택",0,
            "원본 주식·코인 오류자료를 파일당 29MB 이하로 분할",true,false);
        Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION|
            Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(picker,REQUEST_EXPORT_SCOPED_ERRORS);
    }

    private void requestCombinedResearch(String scope){
        if(!("stock".equals(scope)||"coin".equals(scope)||"all".equals(scope)))
            return;
        if(fullExportRunning.get()){
            new AlertDialog.Builder(this).setTitle("연구이력 추출 진행 중")
                .setMessage("기존 추출이 끝난 후 재시도할 수 있습니다.")
                .setPositiveButton("확인",null).show();
            return;
        }
        pendingCombinedResearchScope=scope;
        getSharedPreferences("artitrade_picker_scope_v088",MODE_PRIVATE).edit()
            .putString("research",scope).commit();
        exportStage("research","SELECT_DIR","저장 폴더 선택",0,
            "선택한 폴더에 검증된 연구 ZIP 파트 저장",true,false);
        Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION|
            Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(picker,REQUEST_EXPORT_COMBINED_RESEARCH);
    }

    /** Every exported ZIP part must be below 30 MB (owner rule 2026-11-20: 29,000,000 bytes). */
    private static final long GPT_SAFE_ZIP_PART_BYTES=29_000_000L;


    /** Store the same small, digest-verified JSON beside all ZIP pieces.
      * Plain JSON can be read by the file service even when code execution
      * and compressed ZIP extraction are unavailable. It is NOT a trade fill.
      */
    private void copyAnalysisSidecarToFolder(
            File folder,Uri parent,JSONObject info,java.util.List<Uri> newDocuments,
            boolean allowErrorCancel) throws Exception{
        JSONObject meta=info.optJSONObject("analysis_file");
        if(meta==null)throw new IOException("분석용 JSON 파일 목록 누락");
        String name=meta.getString("name");
        if(!name.matches("ARTITRADE_[A-Z]+_(ERROR_HISTORY|RESEARCH|LEDGER_BACKUP|AI_DEEP)_[A-Za-z0-9_]+_ANALYSIS_READY\\.json"))
            throw new SecurityException("분석용 JSON 파일명 형식 오류");
        File source=new File(folder,name).getCanonicalFile();
        if(!source.getParentFile().equals(folder.getCanonicalFile()))
            throw new SecurityException("분석 JSON 저장 위치가 임시폴더 외부");
        long expectedSize=meta.getLong("bytes");
        String sha=meta.getString("sha256");
        if(!source.isFile()||expectedSize<=0L||expectedSize>2_000_000L||
                expectedSize!=source.length()||!sha.matches("[0-9a-f]{64}"))
            throw new IOException("분석용 JSON 크기 또는 SHA 정보 오류");
        Uri target=DocumentsContract.createDocument(getContentResolver(),parent,
            "application/json",name);
        if(target==null)throw new IOException("분석용 JSON 문서 생성 실패");
        newDocuments.add(target);
        MessageDigest transfer=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(source);
            OutputStream out=getContentResolver().openOutputStream(target,"w")){
            if(out==null)throw new IOException("분석용 JSON 저장 스트림 없음");
            byte[] buffer=new byte[64*1024];int n;
            while((n=in.read(buffer))!=-1){
                if(allowErrorCancel)checkScopedErrorCancel();
                out.write(buffer,0,n);transfer.update(buffer,0,n);
            }
            out.flush();
        }
        if(!sha.equalsIgnoreCase(hex(transfer.digest())))
            throw new IOException("분석용 JSON 복사 SHA-256 불일치");
        MessageDigest stored=MessageDigest.getInstance("SHA-256");
        long size=0;
        try(InputStream in=getContentResolver().openInputStream(target)){
            if(in==null)throw new IOException("분석용 JSON 재조회 실패");
            byte[] buffer=new byte[64*1024];int n;
            while((n=in.read(buffer))!=-1){
                if(allowErrorCancel)checkScopedErrorCancel();
                stored.update(buffer,0,n);size+=n;
            }
        }
        if(size!=expectedSize||!sha.equalsIgnoreCase(hex(stored.digest())))
            throw new IOException("분석용 JSON 최종 해시 불일치");
    }

    private void exportCombinedResearchToFolder(Uri tree,String scope){
        exportBundleToFolder(tree,scope,"research",null,null);
    }

    /** One split-ZIP exporter for research history, the whole-ledger backup and the
      * AI deep export. No ZIP part may exceed GPT_SAFE_ZIP_PART_BYTES (owner rule
      * 2026-11-20). kind: research | ledger | ai. For ai, reportsJson is the finished
      * AI analysis and aiScope its strategy; the evidence reports are built in Python.
      */
    private void exportBundleToFolder(Uri tree,String scope,String kind,
                                      String reportsJson,String aiScope){
        if(!fullExportRunning.compareAndSet(false,true))return;
        final String what="ledger".equals(kind)?"전체 원장 백업":
            "ai".equals(kind)?"AI 정량자료":
            ("all".equals(scope)?"프로그램 전체":"stock".equals(scope)?"주식 통합":"코인 통합")+" 연구이력";
        final String dialogTitle="ledger".equals(kind)?"전체 원장 백업":
            "ai".equals(kind)?"AI 심층 정량자료 추출":null;
        exportStage("research","PREPARE","원본 연구자료 준비",2,
            "SQLite/WAL 스냅샷·ZIP 생성",true,false);
        File progressFile=new File(getCacheDir(),PY_EXPORT_PROGRESS);
        if(progressFile.exists())progressFile.delete();
        new Thread(()->{
            File folder=new File(getCacheDir(),"artitrade_research_bundle_"+System.nanoTime());
            java.util.List<Uri> newDocuments=new java.util.ArrayList<>();
            try{
                if(!folder.mkdirs()&&!folder.isDirectory())
                    throw new IOException("사전 검증 임시폴더 생성 실패");
                if(!Python.isStarted())
                    throw new IllegalStateException("전략엔진 초기화 후 연구자료 추출 가능");
                if(tree==null||!"content".equals(tree.getScheme()))
                    throw new SecurityException("지원되지 않는 저장 폴더");
                try{
                    getContentResolver().takePersistableUriPermission(tree,
                        Intent.FLAG_GRANT_READ_URI_PERMISSION|
                        Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                }catch(SecurityException ignored){}
                File runtime=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
                String metadata=null;
                if("ai".equals(kind)){
                    if(reportsJson==null||aiScope==null)
                        throw new IllegalStateException("AI 분석자료가 없습니다.");
                    // Small explicit runtime telemetry, not credential/secret stores.
                    UiSnapshot current=uiSnapshot;
                    JSONObject perf=new JSONObject()
                        .put("ui_model_preload_ms",current.preloadMs)
                        .put("ui_prepared_rows",current.preloadRows)
                        .put("ui_cached_model_reused",current.reused);
                    JSONObject engine=current.packet.optJSONObject("strategy_runtime");
                    JSONObject modes=engine==null?null:
                        engine.optJSONObject("market_trend_status");
                    if(modes!=null)perf.put("market_trend_runtime",modes);
                    metadata=Python.getInstance()
                        .getModule("android_ai_evidence_export_v046")
                        .callAttr("build_reports",runtime.getAbsolutePath(),
                            aiScope,reportsJson,perf.toString()).toString();
                }
                String raw=Python.getInstance().getModule("android_research_bundle")
                    .callAttr("make_bundle",runtime.getAbsolutePath(),
                        folder.getAbsolutePath(),scope,GPT_SAFE_ZIP_PART_BYTES,
                        progressFile.getAbsolutePath(),kind,null,null,metadata).toString();
                JSONObject info=new JSONObject(raw);
                if(!info.optBoolean("ok")||info.optInt("parts")<=0)
                    throw new IOException("분할 리서치 생성 검증 실패");
                Uri parent=DocumentsContract.buildDocumentUriUsingTree(
                    tree,DocumentsContract.getTreeDocumentId(tree));
                JSONArray parts=info.getJSONArray("files");
                if(parts.length()!=info.optInt("parts"))
                    throw new IOException("분할 파일 목록과 실제 개수 불일치");
                exportStage("research","COPY","ZIP 파트 저장",94,
                    "기존 원장 "+info.optInt("source_files",0)+"개 검증 완료",true,false);
                long verified=0;
                for(int i=0;i<parts.length();i++){
                    JSONObject item=parts.getJSONObject(i);
                    String filename=item.getString("name");
                    if(!filename.matches("ARTITRADE_[A-Z]+_(RESEARCH|LEDGER_BACKUP|AI_DEEP)_[A-Za-z0-9_]+_PART_[0-9]{3}_OF_[0-9]{3}\\.zip"))
                        throw new SecurityException("안전하지 않은 출력 파일명");
                    File source=new File(folder,filename);
                    if(!source.isFile()||source.length()!=item.getLong("bytes")||
                       source.length()>GPT_SAFE_ZIP_PART_BYTES)
                        throw new IOException("29MB 한도 또는 원본 파일 크기 검사 실패");
                    Uri saved=DocumentsContract.createDocument(getContentResolver(),
                        parent,"application/zip",filename);
                    if(saved==null)throw new IOException("선택한 폴더에 ZIP 파일 생성 불가");
                    newDocuments.add(saved);
                    MessageDigest streamed=MessageDigest.getInstance("SHA-256");
                    try(InputStream input=new FileInputStream(source);
                        OutputStream output=getContentResolver().openOutputStream(saved,"w")){
                        if(output==null)throw new IOException("ZIP 저장 스트림 없음");
                        byte[] buf=new byte[1024*1024];int n;
                        while((n=input.read(buf))!=-1){output.write(buf,0,n);streamed.update(buf,0,n);}
                        output.flush();
                    }
                    String expected=item.getString("sha256");
                    if(!expected.equalsIgnoreCase(hex(streamed.digest())))
                        throw new IOException("ZIP 출력 중 SHA-256 불일치");
                    MessageDigest disk=MessageDigest.getInstance("SHA-256");
                    long bytes=0;
                    try(InputStream input=getContentResolver().openInputStream(saved)){
                        if(input==null)throw new IOException("저장된 ZIP 재열기 실패");
                        byte[] buf=new byte[1024*1024];int n;
                        while((n=input.read(buf))!=-1){disk.update(buf,0,n);bytes+=n;}
                    }
                    if(bytes!=source.length()||
                        !expected.equalsIgnoreCase(hex(disk.digest())))
                        throw new IOException("저장된 ZIP 검증 불일치");
                    verified+=bytes;
                    exportStage("research","COPY","ZIP 파트 저장",
                        94+Math.min(5,(i+1)*5/Math.max(1,parts.length())),
                        String.format(Locale.KOREA,"%d/%d파트 · %,d바이트 검증",
                            i+1,parts.length(),verified),true,false);
                }
                copyAnalysisSidecarToFolder(folder,parent,info,newDocuments,false);
                exportStage("research","DONE","연구 ZIP 저장 완료",100,
                    String.format(Locale.KOREA,"모든 파트 %,d바이트 검증",verified),
                    false,false);
                fullLedgerExportResult(true,
                    what+" "+parts.length()+"개 ZIP 저장 완료\n"+
                    "각 ZIP 29MB 이하 · 원본 SQLite/JSON 전체 포함\n"+
                    "검증한 용량 "+String.format(Locale.KOREA,"%,d",verified)+"바이트\n"+
                    "분할 원본은 PC 복원 도구로 다시 결합할 수 있습니다.",true,dialogTitle);
            }catch(Throwable e){
                // A failed multi-file transfer must not masquerade as a complete export.
                for(Uri created:newDocuments){
                    try{DocumentsContract.deleteDocument(getContentResolver(),created);}
                    catch(Exception ignored){}
                }
                new RuntimeCrashStore(this).add("combined_"+kind+"_export",e);
                exportStage("research","FAILED","연구 ZIP 저장 실패",0,
                    e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),
                    false,true);
                fullLedgerExportResult(false,
                    what+" 저장 실패. 불완전한 신규 파일은 가능한 범위에서 정리했습니다.\n"+
                    "기존 원장 데이터는 변경되지 않았습니다.\n"+
                    e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),true,dialogTitle);
            }finally{
                File[] files=folder.listFiles();
                if(files!=null)for(File file:files)if(file.isFile())file.delete();
                folder.delete();
                if(progressFile.exists())progressFile.delete();
                fullExportRunning.set(false);
            }
        },"artitrade-scoped-multipart-research").start();
    }

    private void checkScopedErrorCancel() throws IOException {
        if(errorExportCancelRequested.get()||
            Thread.currentThread().isInterrupted()||scopedErrorCancelMarker().isFile())
            throw new IOException("ARTITRADE_ERROR_EXPORT_CANCELLED");
    }

    private void exportScopedErrorToFolder(Uri tree,String scope){
        if(!fullExportRunning.compareAndSet(false,true))return;
        errorExportCancelRequested.set(false);
        File cancelMarker=scopedErrorCancelMarker();
        if(cancelMarker.exists()&&!cancelMarker.delete()){
            fullExportRunning.set(false);
            exportStage("errors","FAILED","취소 신호 정리 실패",0,
                "이전 중단 표시 파일을 지울 수 없습니다.",false,true);
            return;
        }
        exportStage("errors","PREPARE","원본 오류자료 준비",2,
            "SQLite/WAL 스냅샷·ZIP 생성",true,false);
        File progressFile=new File(getCacheDir(),PY_EXPORT_PROGRESS);
        if(progressFile.exists())progressFile.delete();
        Thread worker=new Thread(()->{
            File folder=new File(getCacheDir(),"artitrade_error_bundle_"+System.nanoTime());
            java.util.List<Uri> newDocuments=new java.util.ArrayList<>();
            try{
                checkScopedErrorCancel();
                if(!folder.mkdirs()&&!folder.isDirectory())
                    throw new IOException("사전 검증 임시폴더 생성 실패");
                if(!Python.isStarted())
                    throw new IllegalStateException("전략엔진 초기화 후 오류자료 추출 가능");
                if(tree==null||!"content".equals(tree.getScheme()))
                    throw new SecurityException("지원되지 않는 저장 폴더");
                try{
                    getContentResolver().takePersistableUriPermission(tree,
                        Intent.FLAG_GRANT_READ_URI_PERMISSION|
                        Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                }catch(SecurityException ignored){}
                File runtime=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
                JSONObject nativeReport=new JSONObject()
                    .put("schema","ARTITRADE_ERROR_HISTORY_V088")
                    .put("scope",scope)
                    .put("exported_at_ms",System.currentTimeMillis())
                    .put("runtime_faults",new RuntimeCrashStore(this).read());
                android.content.SharedPreferences health=getSharedPreferences(
                    "artitrade_process_health_v087",MODE_PRIVATE);
                nativeReport.put("last_memory_sample",
                    health.getString("last_memory_sample",""));
                nativeReport.put("last_checked_exit_ms",
                    health.getLong("last_checked_exit_ms",0L));
                String raw=Python.getInstance().getModule("android_research_bundle")
                    .callAttr("make_bundle",runtime.getAbsolutePath(),
                        folder.getAbsolutePath(),scope,GPT_SAFE_ZIP_PART_BYTES,
                        progressFile.getAbsolutePath(),"errors",
                        nativeReport.toString(),cancelMarker.getAbsolutePath()).toString();
                checkScopedErrorCancel();
                JSONObject info=new JSONObject(raw);
                if(!info.optBoolean("ok")||info.optInt("parts")<=0)
                    throw new IOException("오류이력 ZIP 생성 검증 실패 · 범위="+scope);
                Uri parent=DocumentsContract.buildDocumentUriUsingTree(
                    tree,DocumentsContract.getTreeDocumentId(tree));
                JSONArray parts=info.getJSONArray("files");
                if(parts.length()!=info.optInt("parts"))
                    throw new IOException("분할 파일 목록과 실제 개수 불일치");
                exportStage("errors","COPY","ZIP 파트 저장",94,
                    "기존 원장 "+info.optInt("source_files",0)+"개 검증 완료",true,false);
                long verified=0;
                for(int i=0;i<parts.length();i++){
                    checkScopedErrorCancel();
                    JSONObject item=parts.getJSONObject(i);
                    String filename=item.getString("name");
                    if(!filename.matches("ARTITRADE_[A-Z]+_ERROR_HISTORY_[A-Za-z0-9_]+_PART_[0-9]{3}_OF_[0-9]{3}\\.zip"))
                        throw new SecurityException("안전하지 않은 출력 파일명");
                    File source=new File(folder,filename);
                    if(!source.isFile()||source.length()!=item.getLong("bytes")||
                       source.length()>GPT_SAFE_ZIP_PART_BYTES)
                        throw new IOException("29MB 한도 또는 원본 파일 크기 검사 실패");
                    Uri saved=DocumentsContract.createDocument(getContentResolver(),
                        parent,"application/zip",filename);
                    if(saved==null)throw new IOException("선택한 폴더에 ZIP 파일 생성 불가");
                    newDocuments.add(saved);
                    MessageDigest streamed=MessageDigest.getInstance("SHA-256");
                    try(InputStream input=new FileInputStream(source);
                        OutputStream output=getContentResolver().openOutputStream(saved,"w")){
                        if(output==null)throw new IOException("ZIP 저장 스트림 없음");
                        scopedErrorOutput=output;
                        byte[] buf=new byte[1024*1024];int n;
                        while((n=input.read(buf))!=-1){
                            checkScopedErrorCancel();
                            output.write(buf,0,n);
                            streamed.update(buf,0,n);
                        }
                        checkScopedErrorCancel();
                        output.flush();
                    }finally{
                        scopedErrorOutput=null;
                    }
                    String expected=item.getString("sha256");
                    if(!expected.equalsIgnoreCase(hex(streamed.digest())))
                        throw new IOException("ZIP 출력 중 SHA-256 불일치");
                    MessageDigest disk=MessageDigest.getInstance("SHA-256");
                    long bytes=0;
                    try(InputStream input=getContentResolver().openInputStream(saved)){
                        if(input==null)throw new IOException("저장된 ZIP 재열기 실패");
                        byte[] buf=new byte[1024*1024];int n;
                        while((n=input.read(buf))!=-1){
                            checkScopedErrorCancel();
                            disk.update(buf,0,n);
                            bytes+=n;
                        }
                    }
                    if(bytes!=source.length()||
                        !expected.equalsIgnoreCase(hex(disk.digest())))
                        throw new IOException("저장된 ZIP 검증 불일치");
                    verified+=bytes;
                    exportStage("errors","COPY","ZIP 파트 저장",
                        94+Math.min(5,(i+1)*5/Math.max(1,parts.length())),
                        String.format(Locale.KOREA,"%d/%d파트 · %,d바이트 검증",
                            i+1,parts.length(),verified),true,false);
                }
                checkScopedErrorCancel();
                copyAnalysisSidecarToFolder(folder,parent,info,newDocuments,true);
                exportStage("errors","DONE","오류 ZIP 저장 완료",100,
                    String.format(Locale.KOREA,"모든 파트 %,d바이트 검증",verified),
                    false,false);
                fullLedgerExportResult(true,
                    ("all".equals(scope)?"프로그램 전체":"stock".equals(scope)?"주식 통합":"코인 통합")+
                    " 오류이력 "+parts.length()+"개 ZIP 저장 완료\n"+
                    "각 ZIP 29MB 이하 · 원본 SQLite/JSON 전체 포함\n"+
                    "검증한 용량 "+String.format(Locale.KOREA,"%,d",verified)+"바이트\n"+
                    "분할 원본은 PC 복원 도구로 다시 결합할 수 있습니다.",false,"오류이력 분할 ZIP 추출");
            }catch(Throwable e){
                // A failed or canceled multi-file transfer is never complete.
                for(Uri created:newDocuments){
                    try{DocumentsContract.deleteDocument(getContentResolver(),created);}
                    catch(Exception ignored){}
                }
                boolean cancelled=errorExportCancelRequested.get()||
                    String.valueOf(e.getMessage()).contains("ARTITRADE_ERROR_EXPORT_CANCELLED")||
                    e instanceof InterruptedException;
                if(cancelled){
                    exportStage("errors","CANCELLED","오류 ZIP 추출 중단",0,
                        "사용자 요청에 따라 중단함. 불완전한 ZIP은 정리됨.",false,false);
                    fullLedgerExportResult(false,"오류 추출을 취소했습니다. 기존 원장과 체결 기록은 유지됩니다.",
                        false,"오류이력 추출 취소");
                }else{
                    new RuntimeCrashStore(this).add("combined_error_export",e);
                    exportStage("errors","FAILED","오류 ZIP 저장 실패",0,
                        e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),
                        false,true);
                    fullLedgerExportResult(false,
                        "통합 오류이력 저장 실패. 불완전한 신규 파일은 가능한 범위에서 정리했습니다.\\n"+
                        e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),
                        false,"오류이력 분할 ZIP 추출");
                }
            }finally{
                File[] files=folder.listFiles();
                if(files!=null)for(File file:files)if(file.isFile())file.delete();
                folder.delete();
                if(progressFile.exists())progressFile.delete();
                if(cancelMarker.exists())cancelMarker.delete();
                scopedErrorOutput=null;
                scopedErrorWorker=null;
                errorExportCancelRequested.set(false);
                fullExportRunning.set(false);
            }
        },"artitrade-scoped-multipart-errors");
        scopedErrorWorker=worker;
        worker.start();
    }

    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
        super.onActivityResult(requestCode,resultCode,data);
        if(requestCode==REQUEST_EXPORT_SCOPED_ERRORS){
            String scope=pendingScopedErrorScope;
            pendingScopedErrorScope=null;
            android.content.SharedPreferences picker=getSharedPreferences(
                "artitrade_picker_scope_v088",MODE_PRIVATE);
            if(scope==null||scope.isEmpty())scope=picker.getString("errors",null);
            picker.edit().remove("errors").apply();
            if(resultCode==RESULT_OK&&scope!=null&&data!=null&&data.getData()!=null)
                exportScopedErrorToFolder(data.getData(),scope);
            else exportStage("errors","CANCELLED","오류 ZIP 추출 취소",0,
                "저장 폴더 선택이 취소됨",false,false);
            return;
        }
        if(requestCode==REQUEST_EXPORT_COMBINED_RESEARCH){
            String scope=pendingCombinedResearchScope;
            pendingCombinedResearchScope=null;
            android.content.SharedPreferences picker=getSharedPreferences(
                "artitrade_picker_scope_v088",MODE_PRIVATE);
            if(scope==null||scope.isEmpty())scope=picker.getString("research",null);
            picker.edit().remove("research").apply();
            if(resultCode==RESULT_OK&&scope!=null&&data!=null&&data.getData()!=null)
                exportCombinedResearchToFolder(data.getData(),scope);
            else exportStage("research","CANCELLED","연구 ZIP 추출 취소",0,
                "저장 폴더 선택이 취소됨",false,false);
            return;
        }
        if(requestCode==REQUEST_EXPORT_AI_EVIDENCE){
            String scope=pendingAiExportScope,report=pendingAiExportReport;
            pendingAiExportScope=null;pendingAiExportReport=null;
            if(resultCode==RESULT_OK&&data!=null&&data.getData()!=null
                &&scope!=null&&report!=null)
                exportBundleToFolder(data.getData(),"all","ai",report,scope);
            return;
        }
        if(requestCode==REQUEST_IMPORT_LEDGER){
            if(resultCode==RESULT_OK&&data!=null&&data.getData()!=null)runLedgerImport(data.getData());
            return;
        }
        if(requestCode==REQUEST_EXPORT_FULL_LEDGER){
            android.content.SharedPreferences picker=getSharedPreferences(
                "artitrade_picker_scope_v088",MODE_PRIVATE);
            boolean wanted=pendingFullLedgerBackup||picker.getBoolean("ledger_backup",false);
            pendingFullLedgerBackup=false;
            picker.edit().remove("ledger_backup").apply();
            if(resultCode==RESULT_OK&&wanted&&data!=null&&data.getData()!=null)
                exportBundleToFolder(data.getData(),"all","ledger",null,null);
            else exportStage("research","CANCELLED","전체 원장 백업 취소",0,
                "저장 폴더 선택이 취소됨",false,false);
            return;
        }
    }

    /** A date-only D-day is not a UTC instant and must not shift calendar day. */
    private String researchMoment(Object value){
        if(value==null||value==JSONObject.NULL)return "미기록";
        String raw=String.valueOf(value).trim();
        if(raw.isEmpty()||"null".equalsIgnoreCase(raw))return "미기록";
        if(raw.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}"))return raw;
        if(raw.matches("[0-9]{8}"))return raw.substring(0,4)+"-"+
            raw.substring(4,6)+"-"+raw.substring(6,8);
        return formatKst(value);
    }

    private ColumnQueryV036 tableQuery(String id,String... fields){
        ColumnQueryV036 existing=uiTableQueries.get(id);
        if(existing!=null)return existing;
        ColumnQueryV036 q=new ColumnQueryV036(fields);
        try{
            String saved=getSharedPreferences("artitrade_table_preferences_v036",MODE_PRIVATE)
                .getString(id,"");
            if(!saved.isEmpty()){
                JSONObject conf=new JSONObject(saved);
                JSONArray prior=conf.optJSONArray("order");
                if(prior!=null){
                    java.util.ArrayList<String> newOrder=new java.util.ArrayList<>();
                    for(int i=0;i<prior.length();i++){
                        String key=prior.optString(i,"");
                        if(q.order.contains(key)&&!newOrder.contains(key))newOrder.add(key);
                    }
                    for(String key:q.order)if(!newOrder.contains(key))newOrder.add(key);
                    q.order.clear();q.order.addAll(newOrder);
                }
                JSONArray hidden=conf.optJSONArray("hidden");
                if(hidden!=null)for(int i=0;i<hidden.length();i++){
                    String key=hidden.optString(i,"");
                    if(q.order.contains(key))q.hide(key,true);
                }
                JSONObject filters=conf.optJSONObject("filters");
                if(filters!=null){
                    java.util.Iterator<String> it=filters.keys();
                    while(it.hasNext()){String key=it.next();
                        q.setFilter(key,filters.optString(key,""));
                    }
                }
                String sort=conf.optString("sort","");
                if(q.order.contains(sort)){
                    q.sortColumn=sort;q.descending=conf.optBoolean("desc",false);
                }
            }
        }catch(Exception problem){
            new RuntimeCrashStore(this).add("table_preferences_read_"+id,problem);
        }
        uiTableQueries.put(id,q);
        return q;
    }

    private void saveTableQuery(String id,ColumnQueryV036 q){
        try{
            JSONObject saved=new JSONObject();
            JSONArray order=new JSONArray(),hidden=new JSONArray();
            for(String key:q.columns())order.put(key);
            for(String key:q.hidden)hidden.put(key);
            JSONObject filters=new JSONObject();
            for(Map.Entry<String,String> e:q.filters.entrySet())
                filters.put(e.getKey(),e.getValue());
            saved.put("order",order).put("hidden",hidden)
                .put("filters",filters).put("sort",q.sortColumn)
                .put("desc",q.descending);
            getSharedPreferences("artitrade_table_preferences_v036",MODE_PRIVATE)
                .edit().putString(id,saved.toString()).apply();
        }catch(Exception e){
            new RuntimeCrashStore(this).add("table_preferences_save_"+id,e);
        }
    }

    private void editTableFilter(String id,ColumnQueryV036 q,String key,Runnable redraw){
        EditText edit=new EditText(this);
        edit.setSingleLine(true);
        edit.setText(q.filters.getOrDefault(key,""));
        edit.setHint("포함된 값 입력 (정확히 일치: =값)");
        edit.setTextSize(14);
        edit.setPadding(dp(16),dp(6),dp(13),dp(6));
        new AlertDialog.Builder(this).setTitle(key+" · 값 필터")
            .setView(edit)
            .setNegativeButton("취소",null)
            .setNeutralButton("필터 해제",(d,w)->{
                q.setFilter(key,"");saveTableQuery(id,q);redraw.run();
            })
            .setPositiveButton("적용",(d,w)->{
                q.setFilter(key,edit.getText().toString());
                saveTableQuery(id,q);redraw.run();
            }).show();
    }

    private void tableColumnMenu(View anchor,String id,ColumnQueryV036 q,
                                  String key,Runnable redraw){
        PopupMenu menu=new PopupMenu(this,anchor);
        String[] actions={"오름차순 정렬","내림차순 정렬","값 필터 편집",
            "열 왼쪽으로","열 오른쪽으로",
            q.hidden.contains(key)?"열 다시 표시":"열 숨기기",
            "전체 필터 초기화"};
        for(int i=0;i<actions.length;i++){
            final int action=i;
            menu.getMenu().add(actions[i]).setOnMenuItemClickListener(v->{
                if(action==2){editTableFilter(id,q,key,redraw);return true;}
                if(action==0||action==1){q.sortColumn=key;q.descending=action==1;}
                else if(action==3)q.move(key,-1);
                else if(action==4)q.move(key,1);
                else if(action==5)q.hide(key,!q.hidden.contains(key));
                else if(action==6){q.filters.clear();q.sortColumn="";q.descending=false;}
                saveTableQuery(id,q);redraw.run();return true;
            });
        }
        menu.show();
    }

    /** General action menu: card lists can sort/filter; true tables can also
     * hide/reorder columns. User preferences are retained per market/screen. */
    private void tableOptionsDialog(String id,ColumnQueryV036 q,Runnable redraw){
        String[] choices=new String[q.order.size()+1];
        choices[0]="필터/정렬 초기화 · 모든 열 표시";
        for(int i=0;i<q.order.size();i++){
            String key=q.order.get(i);
            choices[i+1]=(q.hidden.contains(key)?"[숨김] ":"")+humanColumnName(key)+
                (q.filters.containsKey(key)?" · 필터 중":"")+
                (q.sortColumn.equals(key)?(q.descending?" · 내림차순":" · 오름차순"):"");
        }
        new AlertDialog.Builder(this).setTitle("표시 순서 · 정렬 · 필터")
            .setItems(choices,(d,w)->{
                if(w==0){
                    q.filters.clear();q.hidden.clear();
                    q.sortColumn="";q.descending=false;
                    saveTableQuery(id,q);redraw.run();
                }else{
                    String key=q.order.get(w-1);
                    boolean trueTable=id.startsWith("popup/")||id.startsWith("policy/");
                    String[] actions=trueTable?
                        new String[]{"오름차순","내림차순","값 필터",
                            "열 왼쪽으로","열 오른쪽으로",
                            q.hidden.contains(key)?"열 표시":"열 숨김"}:
                        new String[]{"오름차순 정렬","내림차순 정렬","값 필터"};
                    new AlertDialog.Builder(this).setTitle(humanColumnName(key))
                        .setItems(actions,(dialog,action)->{
                            if(action==2){editTableFilter(id,q,key,redraw);return;}
                            if(action==0||action==1){
                                q.sortColumn=key;q.descending=action==1;
                            }else if(action==3)q.move(key,-1);
                            else if(action==4)q.move(key,1);
                            else if(action==5)q.hide(key,!q.hidden.contains(key));
                            saveTableQuery(id,q);redraw.run();
                        }).setNegativeButton("닫기",null).show();
                }
            }).setPositiveButton("닫기",null).show();
    }

    private String humanColumnName(String key){
        switch(key){
            case "identity":return "종목명 / 전략";
            case "name":return "종목명";
            case "strategy":return "전략·시간봉";
            case "when":return "날짜·시간";
            case "buy":return "매수가";
            case "sell":return "매도가 / 목표관측";
            case "goal":return "목표 달성 여부";
            case "reason":return "매수·매도 판단근거";
            case "side":return "매수·매도 여부";
            case "price":return "체결가";
            case "current":return "현재가";
            case "qty":return "수량";
            case "pnl":return "손익금액";
            case "score":return "점수";
            case "status":return "상태";
            case "tf":return "시간봉";
            case "outcome":return "목표도달 판정";
            default:return key;
        }
    }

    private void tableHeaderCell(LinearLayout parent,String title,String key,float weight,
                                 String id,ColumnQueryV036 q,Runnable redraw){
        TextView label=text(title+
            (key.equals(q.sortColumn)?(q.descending?" ▼":" ▲"):"")+
            (q.filters.containsKey(key)?" •":""),12);
        label.setTextColor(Color.rgb(215,230,250));
        label.setGravity(Gravity.CENTER_VERTICAL|Gravity.LEFT);
        label.setPadding(dp(7),0,dp(3),0);
        label.setMaxLines(3);
        label.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        label.setOnClickListener(v->{
            q.sort(key);saveTableQuery(id,q);redraw.run();
        });
        label.setOnLongClickListener(v->{
            tableColumnMenu(v,id,q,key,redraw);return true;
        });
        parent.addView(label,new LinearLayout.LayoutParams(0,-1,weight));
    }

    private void filterAndSortHistory(java.util.List<HistoryRow> data,
                                     ColumnQueryV036 q,
                        java.util.function.Function<HistoryRow,Map<String,String>> values){
        // Compute each formatted row only once. Re-formatting dates/prices
        // inside an O(n log n) sorting comparator could freeze a 3k+ row UI.
        Map<HistoryRow,Map<String,String>> prepared=new HashMap<>();
        for(HistoryRow row:data)prepared.put(row,values.apply(row));
        data.removeIf(row->!q.matches(prepared.get(row)));
        if(q.sortColumn.isEmpty())return;
        data.sort((left,right)->{
            int n=ColumnQueryV036.compare(
                prepared.get(left).get(q.sortColumn),
                prepared.get(right).get(q.sortColumn));
            return q.descending?-n:n;
        });
    }

    private void researchPopupCell(LinearLayout row,String value,float weight,boolean header,int color){
        TextView t=text(value,header?12:12);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL|Gravity.LEFT);
        t.setPadding(dp(7),dp(4),dp(4),dp(4));
        t.setMaxLines(header?2:4);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        row.addView(t,new LinearLayout.LayoutParams(0,-1,weight));
    }

    private String[] researchBuyCell(HistoryRow source){
        JSONObject row=source.row;
        boolean bought=bool(row,"bought","actually_bought","filled");
        boolean observed=bool(row,"entry_observed","virtual_entered","shadow_entered");
        double price=num(row,"buy_price");
        Object at=firstValue(row,"buy_at");
        if(bought){
            String prefix="실거래 매수";
            return new String[]{prefix+"  "+(finite(price)&&price>0?WonFormat.price(price):"미기록"),
                researchMoment(at)};
        }
        double virtual=num(row,"virtual_buy_price");
        if(observed&&finite(virtual)&&virtual>0){
            String prefix="gmo".equals(source.source)?"D+1 공식시가":"가상 진입가";
            return new String[]{prefix+"  "+WonFormat.price(virtual),
                researchMoment(firstValue(row,"virtual_buy_at","first_observed_limit_touch"))};
        }
        double reference=num(row,"limit_price","buy_reference_price");
        if(finite(reference)&&reference>0)
            return new String[]{"매수 기준가  "+WonFormat.price(reference)+" (미체결)",
                "체결일 없음"};
        return new String[]{"매수가 미기록","체결일 없음"};
    }

    /** Only an original recorded SELL price may be displayed as a filled sale. */
    private String[] researchSellCell(HistoryRow source){
        JSONObject row=source.row;
        boolean bought=bool(row,"bought","actually_bought","filled");
        double sold=num(row,"sell_price");
        Object at=firstValue(row,"sell_at");
        String evidence=row.optString("sell_evidence","");
        // Recover post-entry maximum and its true bar timestamp from the
        // market-data API; never mistake candidate_forward.last_ts for a peak.
        boolean minuteVerified="VERIFIED_MINUTE_BAR".equals(
            row.optString("observed_max_evidence",""));
        double fetchedHigh=num(row,"observed_max_price");
        Object fetchedPeak=firstValue(row,"observed_max_at");
        int precision=row.optInt("forward_high_precision_seconds",60);
        String precisionText=precision==60?"1분봉":"5분봉";
        boolean gotHigh=minuteVerified&&finite(fetchedHigh)&&fetchedHigh>0&&fetchedPeak!=null;
        String highLine=gotHigh?
            "후속고가  "+WonFormat.price(fetchedHigh)+"  ("+precisionText+")":"";
        String peakLine=gotHigh?researchMoment(fetchedPeak):"";
        if(bought&&!evidence.isEmpty()&&finite(sold)&&sold>0&&at!=null){
            String tag="실거래 매도";
            return gotHigh?
                new String[]{tag+" "+WonFormat.price(sold)+" · "+highLine,
                    "매도 "+researchMoment(at)+" · 고점 "+peakLine}:
                new String[]{tag+"  "+WonFormat.price(sold),researchMoment(at)};
        }
        double virtual=num(row,"virtual_sell_price");
        Object virtualAt=firstValue(row,"virtual_sell_at");
        if(!bought&&!row.optString("virtual_sell_evidence","").isEmpty()&&
           finite(virtual)&&virtual>0&&virtualAt!=null)
            return new String[]{"가상매도  "+WonFormat.price(virtual)+" (모의체결)",
                researchMoment(virtualAt)};

        // Observed one-minute highs / BOOK_BID price paths are NEVER a
        // broker or PAPER SELL. But they must not be hidden as '미기록'.
        double observed=num(row,"observed_target_price");
        Object observedAt=firstValue(row,"observed_target_at");
        // AT candidate_forward is a summary, not independently cross-checked
        // one-minute bars. Keep source observations in research records but
        // never advertise them as a verified intraday high or target touch.
        if(!"at".equals(source.source)&&finite(observed)&&observed>0&&observedAt!=null&&
           !row.optString("observed_target_evidence","").isEmpty()){
            return new String[]{"목표 고가관측  "+WonFormat.price(observed)+" (매도 체결 아님)",
                researchMoment(observedAt)};
        }
        Object touched=firstValue(row,"first_observed_target_after_touch");
        double threshold=num(row,"first_target","target");
        if(!"at".equals(source.source)&&touched!=null&&finite(threshold)&&threshold>0)
            return new String[]{"목표가격 관측  "+WonFormat.price(threshold)+" (매도 체결 아님)",
                researchMoment(touched)};
        // The original GMO engine records PAPER last-exit time separately from
        // the *first-target* sale. Show it as final exit, never as first TP.
        Object lastExit=firstValue(row,"last_exit_at","paper_last_exit_at");
        if(bought&&lastExit!=null&&!row.optString("sell_reason","").isEmpty()){
            return new String[]{"최종매도 시각 · 1차 목표매도 여부 별도",
                researchMoment(lastExit)};
        }
        if(gotHigh)
            return new String[]{highLine,peakLine};
        if("at".equals(source.source)&&(row.has("observed_max_unverified")||
              row.has("last_observed_at"))){
            String state=row.optString("forward_high_status","");
            if("SOURCE_UNAVAILABLE".equals(state))
                return new String[]{"후속고가 시세 API 재조회 중","최고가·분봉시각 원본 조회"};
            if("ENTRY_TIMESTAMP_MISSING".equals(state))
                return new String[]{"후속고가 매수시각 확인 필요","원본 매수 체결시각 미연결"};
            return new String[]{"후속고가 시세 API 조회 중",
                "매수 이후 고가·발생시각 조회"};
        }
        String quality=row.optString("observation_status","");
        if("DATA_GAP".equals(quality))
            return new String[]{"1분봉 수집 누락 · 목표 판정보류",
                "미관측 "+row.optInt("missing_observation_minutes",0)+"분"};
        if("NO_OBSERVATIONS".equals(quality))
            return new String[]{"후속 관측자료 0건 · 승계/시세 수집 점검",
                "원본 시각 미기록"};
        if(bought&&"HIT".equalsIgnoreCase(row.optString("outcome","")))
            return new String[]{"1차 매도 완료 표시 · 원장 체결가격/시각 미연결",
                "원본 executions 확인 필요"};
        if("MISS".equalsIgnoreCase(row.optString("outcome","")))
            return new String[]{"목표 미달성 확정 · 1차 목표체결 없음",
                "최종 시각 미기록"};
        return new String[]{"후속 관측 중 · 목표판정 미확정",
            "매도체결/고가관측 근거 없음"};
    }

    private boolean researchGoalVerified(HistoryRow source){
        JSONObject r=source.row;
        String outcome=r.optString("outcome","").toUpperCase(Locale.ROOT);
        if("MISS".equals(outcome)){
            return bool(r,"closed")||bool(r,"horizon_complete")||
                "NOT_TOUCHED_15_FINAL_DAYS".equals(
                    r.optString("research_5pct_status",""));
        }
        if(!"HIT".equals(outcome))return false;
        if(bool(r,"bought","actually_bought","filled")){
            // Original first_sold / first_target_filled is set after a real
            // account/PAPER first target sale, even if price is missing.
            return bool(r,"target_hit","first_target_filled")||
                !r.optString("sell_evidence","").isEmpty();
        }
        return !r.optString("virtual_sell_evidence","").isEmpty()||
               !r.optString("observed_target_evidence","").isEmpty()||
               "TOUCHED_HIGH_NOT_FILL".equals(
                   r.optString("research_5pct_status",""));
    }

    private Map<String,String> researchPopupValues(HistoryRow item){
        JSONObject r=item.row;
        boolean bought=bool(r,"bought","actually_bought","filled");
        boolean entered=bool(r,"entry_observed","virtual_entered","shadow_entered");
        String frame=item.frame.isEmpty()?item.source:item.frame;
        String identity=nameOf(r)+"\n"+HistorySelection.strategyTag(item.source,frame)
            +" · "+ResearchBandSelection.eventType(bought,entered);
        String day="gmo".equals(item.source)?"D일 ":"조건충족일 ";
        Object signal="gmo".equals(item.source)?
            firstValue(r,"gmo_event_date","event_date","at"):
            firstValue(r,"at","signal_ts","created_at","ref_ts");
        String[] buy=researchBuyCell(item),sell=researchSellCell(item);
        String outcome=ResearchBandSelection.goalSymbol(
            r.optString("outcome",""),researchGoalVerified(item));
        Map<String,String> values=new HashMap<>();
        values.put("identity",identity);
        values.put("when",day+researchMoment(signal));
        values.put("buy",buy[0]+"\n"+buy[1]);
        values.put("sell",sell[0]+"\n"+sell[1]);
        values.put("goal",outcome);
        return values;
    }

    private String popupColumnTitle(String key){
        switch(key){
            case "identity":return "종목명 / 전략";
            case "when":return "조건충족일 (D일)";
            case "buy":return "매수가 (일자)";
            case "sell":return "매도가 / 목표관측 (일자)";
            case "goal":return "목표달성 O/X";
            default:return key;
        }
    }
    private float popupColumnWidth(String key){
        switch(key){
            case "identity":return 2.05f;
            case "when":return 1.65f;
            case "buy":return 2.15f;
            case "sell":return 2.40f;
            case "goal":return 0.90f;
            default:return 1f;
        }
    }

    private View researchBandPopupRow(HistoryRow item,int position,ColumnQueryV036 columns){
        LinearLayout row=new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(bg(position%2==0?
            PremiumUi.SURFACE:PremiumUi.SURFACE_HIGH,0,5));
        Map<String,String> values=researchPopupValues(item);
        for(String key:columns.visibleColumns()){
            String value=values.getOrDefault(key,"미기록");
            int tint="goal".equals(key)?
                "O".equals(value)?Color.rgb(76,228,180):
                "X".equals(value)?Color.rgb(251,121,145):PremiumUi.MUTED:
                "buy".equals(key)?Color.rgb(150,207,247):
                "sell".equals(key)?Color.rgb(162,214,186):PremiumUi.TEXT;
            researchPopupCell(row,value,popupColumnWidth(key),false,tint);
        }
        row.setMinimumHeight(dp(83));
        return row;
    }

    private void showResearchBandPopup(String frame,String band,String entrySide){
        java.util.List<HistoryRow> all=selectedHistory("research");
        java.util.ArrayList<HistoryRow> sourceRows=new java.util.ArrayList<>();
        for(HistoryRow item:all){
            JSONObject r=item.row;
            if(r==null)continue;
            String candidateFrame=timeFrameOf(r);
            if(candidateFrame.isEmpty())candidateFrame=item.source;
            double score=num(r,"score","gmo_score_at_signal",
                "original_score","signal_score");
            boolean bought=bool(r,"bought","actually_bought","filled");
            boolean entered=bool(r,"entry_observed","virtual_entered","shadow_entered");
            if(ResearchBandSelection.matches(candidateFrame,score,frame,band)
                && ResearchBandSelection.includeInPopup(bought,entered,entrySide))
                sourceRows.add(item);
        }
        String section="gmo".equals(frame)?"수급매매":"close".equals(frame)?
            "종가베팅":tfLabel(frame);
        String bandLabel=ResearchScoreGrid.NO_SCORE.equals(band)?band:band+"점";
        String entryLabel="actual".equals(entrySide)?"실제 매매":"가상 진입";
        String id="popup/"+market+"/"+strategy+"/"+frame+"/"+band+"/"+entrySide;
        ColumnQueryV036 columns=tableQuery(id,"identity","when","buy","sell","goal");
        final java.util.ArrayList<HistoryRow> shown=new java.util.ArrayList<>();

        LinearLayout body=new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setBackgroundColor(PremiumUi.BG);
        body.setPadding(dp(7),dp(2),dp(7),dp(3));
        LinearLayout tools=new LinearLayout(this);
        tools.setGravity(Gravity.CENTER_VERTICAL);
        TextView note=text("",12);
        note.setTextColor(Color.rgb(174,204,232));
        note.setMaxLines(2);
        tools.addView(note,new LinearLayout.LayoutParams(0,dp(45),1));
        Button prefs=button("열 · 필터",false,()->{});
        prefs.setTextSize(12);
        tools.addView(prefs,new LinearLayout.LayoutParams(dp(90),dp(38)));
        body.addView(tools,new LinearLayout.LayoutParams(-1,dp(49)));

        LinearLayout headers=new LinearLayout(this);
        headers.setOrientation(LinearLayout.HORIZONTAL);
        headers.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,5));
        body.addView(headers,new LinearLayout.LayoutParams(-1,dp(48)));

        android.widget.ListView list=new android.widget.ListView(this);
        list.setDividerHeight(dp(4));
        list.setCacheColorHint(Color.TRANSPARENT);
        list.setSelector(android.R.color.transparent);
        android.widget.BaseAdapter adapter=new android.widget.BaseAdapter(){
            @Override public int getCount(){return shown.size();}
            @Override public Object getItem(int position){return shown.get(position);}
            @Override public long getItemId(int position){return position;}
            @Override public View getView(int position,View convertView,
                                          android.view.ViewGroup parent){
                return researchBandPopupRow(shown.get(position),position,columns);
            }
        };
        list.setAdapter(adapter);
        int listHeight=Math.min((int)(getResources().getDisplayMetrics().heightPixels*.55f),
            dp(91)*Math.max(1,Math.min(sourceRows.size(),8)));
        body.addView(list,new LinearLayout.LayoutParams(-1,listHeight));
        final Runnable[] redraw=new Runnable[1];
        redraw[0]=()->{
            shown.clear();shown.addAll(sourceRows);
            filterAndSortHistory(shown,columns,this::researchPopupValues);
            headers.removeAllViews();
            for(String key:columns.visibleColumns()){
                tableHeaderCell(headers,popupColumnTitle(key),key,
                    popupColumnWidth(key),id,columns,redraw[0]);
            }
            note.setText(section+" · "+bandLabel+" · "+entryLabel+
                " "+shown.size()+"/"+sourceRows.size()+"건");
            adapter.notifyDataSetChanged();
        };
        prefs.setOnClickListener(v->tableOptionsDialog(id,columns,redraw[0]));
        redraw[0].run();
        AlertDialog dialog=new AlertDialog.Builder(this)
            .setTitle(section+" · "+bandLabel+" · "+entryLabel+" 종목")
            .setView(body)
            .setPositiveButton("닫기",null)
            .create();
        dialog.show();
        if(dialog.getWindow()!=null)
            dialog.getWindow().setLayout(
                (int)(getResources().getDisplayMetrics().widthPixels*.96f),-2);
    }

    private Map<String,String> researchListValues(HistoryRow item){
        JSONObject row=item.row;
        Map<String,String> values=researchPopupValues(item);
        values.put("name",nameOf(row));
        values.put("strategy",HistorySelection.strategyTag(item.source,item.frame));
        values.put("score",Double.toString(num(row,"score","gmo_score_at_signal",
            "original_score","signal_score")));
        values.put("outcome",row.optString("outcome","PENDING"));
        values.put("reason",reasonOf(row));
        return values;
    }


    // AI analysis export reuses the existing complete WAL-safe ledger backup.
    // No report is extracted until the user selects an Android SAF destination.
    private void requestAiEvidenceExport(){
        final String chosenScope=aiScope();
        if(aiAnalysisRunning||aiAnalysisReport==null||
            !chosenScope.equals(aiAnalysisScope)||
            !chosenScope.equals(aiAnalysisReport.optString("scope",""))){
            new AlertDialog.Builder(this).setTitle("AI 분석자료 없음")
                .setMessage("선택한 전략에서 '분석 시작'을 먼저 완료한 뒤 추출하십시오.")
                .setPositiveButton("확인",null).show();
            return;
        }
        if(fullExportRunning.get()){
            new AlertDialog.Builder(this).setTitle("원장 추출 진행 중")
                .setMessage("기존 추출이 끝난 뒤 다시 요청하십시오.")
                .setPositiveButton("확인",null).show();
            return;
        }
        pendingAiExportScope=chosenScope;
        pendingAiExportReport=aiAnalysisReport.toString();
        // Split parts (<30 MB each) go into a chosen folder, never one big ZIP.
        Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        picker.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION|
            Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(picker,REQUEST_EXPORT_AI_EVIDENCE);
    }

    // Manual analysis of the EXACT selected stock/coin strategy. No broker
    // order, strategy setting, exchange execution, or source database is edited.
    private void runAiAnalysis(){
        if(aiAnalysisRunning)return;
        final String chosenMarket=market;
        final String chosenStrategy=strategy;
        final String scope=chosenMarket+"/"+chosenStrategy;
        final JSONObject researchPacket=research(chosenMarket,chosenStrategy);
        final JSONObject ledgerPacket=ledger(chosenMarket,chosenStrategy);
        aiAnalysisRunning=true;
        aiAnalysisScope=scope;
        aiAnalysisReport=null;
        aiAnalysisError="";
        render();
        io.execute(()->{
            JSONObject report=null;
            String error="";
            try{
                if(!Python.isStarted())
                    throw new IllegalStateException("전략 엔진 연결 전");
                File folder=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
                String raw=Python.getInstance().getModule("ai_strategy_analysis_v040")
                    .callAttr("analyze",folder.getAbsolutePath(),
                        chosenMarket,chosenStrategy,
                        researchPacket.toString(),ledgerPacket.toString()).toString();
                report=new JSONObject(raw);
                if(!report.optBoolean("ok",false)||
                    !scope.equals(report.optString("scope","")))
                    error=report.optString("message","선택한 전략의 분석값이 아님");
            }catch(Exception ex){
                error="분석 오류: "+ex.getClass().getSimpleName()+
                      (ex.getMessage()==null?"":" · "+ex.getMessage());
                new RuntimeCrashStore(this).add("ai_analysis_v040",ex);
            }
            final JSONObject done=report;
            final String failure=error;
            main.post(()->{
                if(scope.equals(aiAnalysisScope)){
                    aiAnalysisReport=failure.isEmpty()?done:null;
                    aiAnalysisError=failure;
                }
                aiAnalysisRunning=false;
                if("analysis".equals(page)&&
                   scope.equals(market+"/"+strategy)&&!integratedMode)render();
            });
        });
    }

    private void aiStatistic(LinearLayout row,String title,String value,int tint){
        LinearLayout tile=new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setGravity(Gravity.CENTER);
        tile.setPadding(dp(3),dp(6),dp(3),dp(7));
        tile.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,10));
        TextView number=text(value,25);
        number.setGravity(Gravity.CENTER);
        number.setTypeface(null,Typeface.BOLD);
        number.setTextColor(tint);
        autoSingle(number,17,25);
        tile.addView(number,new LinearLayout.LayoutParams(-1,dp(34)));
        TextView label=text(title,14);
        label.setGravity(Gravity.CENTER);
        label.setTextColor(PremiumUi.MUTED);
        label.setSingleLine(true);
        tile.addView(label,new LinearLayout.LayoutParams(-1,dp(23)));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(70),1);
        if(row.getChildCount()>0)lp.setMargins(dp(6),0,0,0);
        row.addView(tile,lp);
    }
    private void aiTitle(LinearLayout parent,String textValue,int topPadding){
        TextView h=text(textValue,16);
        h.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        h.setTextColor(Color.rgb(198,220,240));
        h.setPadding(dp(2),dp(topPadding),dp(1),dp(5));
        parent.addView(h);
    }
    private String aiFormatPct(JSONObject obj,String key){
        if(obj==null||obj.isNull(key)||!obj.has(key))return "—";
        return String.format(Locale.KOREA,"%+.2f%%",obj.optDouble(key));
    }
    private String aiFormatScore(JSONObject obj,String key){
        if(obj==null||obj.isNull(key)||!obj.has(key))return "—";
        return String.format(Locale.KOREA,"%+.1f",obj.optDouble(key));
    }
    // Only conclusions are rendered. ATR, RSI, Williams, per-trade volumes,
    // buy/exit indicator snapshots and market-score histories stay private
    // in the scope-specific research SQLite and exports.
    private void aiFinding(LinearLayout parent,String heading,String value,
                           int ink,boolean action){
        LinearLayout panel=new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(12),dp(10),dp(12),dp(11));
        panel.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,10));
        TextView title=text(heading,15);
        title.setTypeface(Typeface.create("sans-serif-medium",Typeface.BOLD));
        title.setTextColor(ink);
        panel.addView(title);
        TextView detail=text(value,17);
        detail.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        detail.setTextColor(action?Color.rgb(108,235,194):PremiumUi.TEXT);
        detail.setMaxLines(6);
        detail.setPadding(0,dp(7),0,dp(1));
        panel.addView(detail);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(0,dp(7),0,0);
        parent.addView(panel,lp);
    }
    private void addPostSaleV053Card(JSONObject report){
        JSONObject data=report.optJSONObject("post_sale_tracking_v053");
        if(data==null)return;
        LinearLayout panel=card();
        TextView headline=text("매도 이후 후속 고가 추적 · V053",18);
        headline.setTypeface(null,Typeface.BOLD);
        panel.addView(headline);
        if(!data.optBoolean("ok",false)){
            TextView notice=text("후속 추적 자료를 확인하지 못함 · "+
                data.optString("reason","매도 관측자료 없음"),13);
            notice.setTextColor(PremiumUi.MUTED);
            panel.addView(notice);
            content.addView(panel);return;
        }
        JSONArray counts=data.optJSONArray("cohorts");
        int actual=0,paper=0,complete=0,noQuotes=0;
        if(counts!=null)for(int i=0;i<counts.length();i++){
            JSONObject group=counts.optJSONObject(i);
            if(group==null)continue;
            if("ACTUAL_FILLED".equals(group.optString("cohort")))actual+=group.optInt("n");
            else if("PAPER".equals(group.optString("cohort")))paper+=group.optInt("n");
            if("COMPLETE".equals(group.optString("status")))complete+=group.optInt("n");
            if("ENDED_NO_OBSERVATION".equals(group.optString("status"))||
               "EXPIRED_NO_OBSERVATION".equals(group.optString("status")))
                noQuotes+=group.optInt("n");
        }
        panel.addView(text("실제 매수 후 추적 "+actual+"건 · PAPER 가상 추적 "+
            paper+"건 · 완료 "+complete+"건",13));
        SimpleDateFormat display=new SimpleDateFormat("MM/dd HH:mm:ss",Locale.KOREA);
        display.setTimeZone(TimeZone.getTimeZone("Asia/Seoul"));
        JSONArray cases=data.optJSONArray("cases");
        JSONArray histories=data.optJSONArray("high_history_preview");
        if(cases==null||cases.length()==0){
            TextView empty=text("아직 매도/가상매도 이후 확인된 추적 사례 없음",13);
            empty.setTextColor(PremiumUi.MUTED);
            panel.addView(empty);
        }else for(int i=0;i<Math.min(8,cases.length());i++){
            JSONObject item=cases.optJSONObject(i);
            if(item==null)continue;
            long sold=item.optLong("exit_ts",0);
            long peakAt=item.optLong("peak_at",0);
            boolean peak=item.has("peak")&&!item.isNull("peak");
            String label=("ACTUAL_FILLED".equals(item.optString("cohort"))?
                    "실제":"PAPER")+
                " · "+item.optString("symbol")+" · "+tfLabel(item.optString("frame"));
            TextView head=text(label,13);
            head.setTypeface(null,Typeface.BOLD);
            head.setPadding(0,dp(9),0,0);
            panel.addView(head);
            String soldLabel=(sold>0?display.format(new Date(sold*1000L)):"시각 미확인");
            String first="매도"+("EXPECTED".equals(item.optString("exit_evidence"))?
                         " 예상":" 확인")+" "+soldLabel;
            if(peak){
                String observed=display.format(new Date(peakAt*1000L));
                first+=" · 후속 최고 "+WonFormat.price(item.optDouble("peak"))+
                    " · 매수 대비 "+String.format(Locale.KOREA,"%+.2f%%",
                                  item.optDouble("peak_pct"))+
                    " · "+observed;
            }else{
                first+=" · 후속 고가 미수신";
            }
            TextView detail=text(first,12);
            detail.setTextColor(PremiumUi.MUTED);
            panel.addView(detail);
            if(histories!=null)for(int k=0;k<histories.length();k++){
                JSONObject history=histories.optJSONObject(k);
                if(history==null||!item.optString("case_id").equals(
                    history.optString("case_id")))continue;
                JSONArray steps=history.optJSONArray("peak_updates");
                if(steps!=null)for(int j=0;j<Math.min(4,steps.length());j++){
                    JSONObject step=steps.optJSONObject(j);
                    if(step==null)continue;
                    TextView mark=text(" ↳ 최고가 갱신 "+
                        display.format(new Date(step.optLong("high_at")*1000L))+
                        "  "+WonFormat.price(step.optDouble("price"))+
                        "  ("+String.format(Locale.KOREA,"%+.2f%%",
                               step.optDouble("pct_from_buy"))+")",11);
                    mark.setTextColor(PremiumUi.MUTED);
                    panel.addView(mark);
                }
                break;
            }
        }
        if(noQuotes>0||data.optInt("dropped_ticks",0)>0){
            TextView warning=text("관측시세 누락 "+noQuotes+"건 · 시세 수신 버퍼 초과 "+
                data.optInt("dropped_ticks",0)+"회. 관측되지 않은 고가는 추정하지 않음",12);
            warning.setTextColor(Color.rgb(229,190,124));
            warning.setPadding(0,dp(6),0,0);
            panel.addView(warning);
        }
        content.addView(panel);
    }

    private void addComprehensiveV052Card(JSONObject report){
        JSONObject overall=report.optJSONObject("comprehensive_v052");
        if(overall==null)return;
        LinearLayout panel=card();
        TextView title=text("종목별 종합 분석 · 전체 저장자료 연계",18);
        title.setTypeface(null,Typeface.BOLD);
        panel.addView(title);
        if(!overall.optBoolean("ok",false)){
            TextView warning=text("종합분석 미완료 · "+
                overall.optString("error","근거자료 확인 필요"),13);
            warning.setTextColor(Color.rgb(241,164,155));
            panel.addView(warning);
            content.addView(panel);
            return;
        }
        int linked=overall.optInt("total_linked_cases",0);
        int filled=overall.optInt("filled_cases",0);
        int virtual=overall.optInt("unfilled_virtual_candidates",0);
        int roi=overall.optInt("closed_with_verified_roi",0);
        TextView summary=text("연결된 종목 사례 "+number(linked)+"건  ·  체결기록 "+
            number(filled)+"건  ·  미매수 관측 "+number(virtual)+
            "건  ·  수익률 확인 "+number(roi)+"건",13);
        summary.setPadding(0,dp(6),0,dp(4));
        panel.addView(summary);
        JSONObject modes=overall.optJSONObject("by_execution_mode");
        String byMode="실거래(가상계좌) "+(modes==null?0:modes.optInt("PAPER",0)+modes.optInt("LIVE",0)+modes.optInt("UNKNOWN_FILLED_LEDGER",0))+
            " · PAPER(미매수) "+(modes==null?0:modes.optInt("SHADOW_UNFILLED",0));
        TextView modeLine=text(byMode,12);
        modeLine.setTextColor(PremiumUi.MUTED);
        panel.addView(modeLine);
        TextView sources=text("원본 자료 "+overall.optInt("source_files_audited",0)+
            "개 파일 · "+overall.optInt("source_tables_audited",0)+
            "개 테이블 점검 · 정량 요인 "+overall.optInt("distinct_numeric_factors",0)+
            "종 연결",12);
        sources.setPadding(0,dp(6),0,0);
        panel.addView(sources);
        JSONArray factors=overall.optJSONArray("factors_preview");
        aiTitle(panel,"시점검증된 매수 전 요인 비교 · 자동 매매 반영 없음",9);
        if(factors==null||factors.length()==0){
            TextView empty=text("유효 거래·지표 표본 부족 또는 연결 근거 미확인 · "+
                "조건 변경 없이 계속 수집",13);
            empty.setTextColor(PremiumUi.MUTED);
            panel.addView(empty);
        }else{
            for(int i=0;i<Math.min(5,factors.length());i++){
                JSONObject factor=factors.optJSONObject(i);
                if(factor==null)continue;
                String name=factor.optString("feature","지표");
                if(name.length()>42)name=name.substring(0,42)+"…";
                String result=name+" · "+factor.optString("frame","")+
                    " · "+factor.optString("execution_mode","")+
                    " · 비교 "+factor.optInt("samples",0)+"건";
                TextView label=text(result,12);
                label.setPadding(0,dp(6),0,0);
                panel.addView(label);
                TextView effect=text("상위·하위 수익률 차이 "+
                    String.format(Locale.KOREA,"%+.2f%%p",factor.optDouble("delta_pp",0))+
                    " · "+("DIRECTION_REPLICATED".equals(factor.optString("status"))?
                        "기간 분리 방향 재현":"탐색 단계"),11);
                effect.setTextColor(PremiumUi.MUTED);
                panel.addView(effect);
            }
        }
        int unlinked=overall.optInt("source_tables_unlinked",0);
        int skipped=overall.optInt("source_files_skipped",0);
        JSONObject truncated=overall.optJSONObject("sidecar_truncated");
        int cut=truncated==null?0:truncated.length();
        if(unlinked>0||skipped>0||cut>0){
            TextView note=text("추가 연결 검증 필요: 미연결 원본 테이블 "+
                unlinked+"개 · 파일 점검 제외 "+skipped+
                "개 · 분석 입력 제한 테이블 "+cut+
                "개 (원본 ZIP에는 보존)",12);
            note.setTextColor(Color.rgb(229,190,124));
            note.setPadding(0,dp(9),0,0);
            panel.addView(note);
        }
        content.addView(panel);
    }

    private void addApprovedEvidenceCard(JSONObject report){
        JSONObject evidence=report.optJSONObject("approved_metrics_v048");
        if(evidence==null)return;
        LinearLayout panel=card();
        TextView heading=text("매수·보유·청산 정량 기록",18);
        heading.setTypeface(null,Typeface.BOLD);
        panel.addView(heading);
        int n=evidence.optInt("entry_records",0);
        JSONObject roles=evidence.optJSONObject("by_role");
        JSONObject modes=evidence.optJSONObject("by_execution_kind");
        String counts="총 "+n+"건  ·  실제·모의 체결 "+(roles==null?0:
            roles.optInt("ACTUAL",0))+"건  ·  가상추적 "+(roles==null?0:
            roles.optInt("VIRTUAL",0))+"건";
        TextView summary=text(counts,13);
        summary.setTextColor(PremiumUi.MUTED);
        summary.setPadding(0,dp(6),0,dp(6));
        panel.addView(summary);
        String[] keys={"02","05","09","10","11","13","14","15","16"};
        String[] labels={"호가 스프레드","주문 단계별 지연","매수봉 캔들 형태",
            "ATR·볼린저","진입 전 VWAP","진입 후 MFE·MAE",
            "단계별 청산","기준시장 대비 성과","공격적 체결량·CVD"};
        JSONObject coverage=evidence.optJSONObject("coverage");
        for(int i=0;i<keys.length;i++){
            JSONObject metric=coverage==null?null:coverage.optJSONObject(keys[i]);
            int available=metric==null?0:metric.optInt("known",0);
            TextView line=text(labels[i]+"  "+available+"/"+n+"건 수집",12);
            line.setTextColor(available>0?Color.rgb(106,223,183):
                              Color.rgb(170,186,205));
            line.setPadding(0,dp(2),0,dp(2));
            panel.addView(line);
        }
        JSONObject confidence=evidence.optJSONObject("17");
        TextView stat=text("성과통계 검증 거래 "+
              (confidence==null?0:confidence.optInt("verified_closed_n",0))+
              "건 · 95% 신뢰구간은 검증 종료거래 20건 이상에서 산출",12);
        stat.setTextColor(PremiumUi.MUTED);
        stat.setPadding(0,dp(8),0,dp(4));
        panel.addView(stat);
        content.addView(panel,new LinearLayout.LayoutParams(-1,-2));
    }

    private void addTrendResearchCard(JSONObject report){
        JSONObject rsiTrend=report.optJSONObject("market_trend_rsi20");
        if(rsiTrend!=null&&rsiTrend.optInt("signals",0)>0){
            LinearLayout rsiCard=card();
            TextView rsiTitle=text("마켓트렌드 RSI(20) 분석",17);
            rsiTitle.setTextColor(Color.rgb(110,218,185));
            rsiCard.addView(rsiTitle);
            int signalCount=rsiTrend.optInt("signals",0);
            int filledCount=rsiTrend.optInt("filled",0);
            int virtualCount=rsiTrend.optInt("virtual",0);
            int stopCount=rsiTrend.optInt("stop_exits",0);
            TextView rsiEvidence=text("관측 신호 "+signalCount+"건 · 거래체결 "+filledCount+
                "건 · 미매수 가상 "+virtualCount+"건",13);
            rsiEvidence.setPadding(0,dp(7),0,dp(3));
            rsiCard.addView(rsiEvidence);
            TextView risk=text("−9% 강제손절 "+stopCount+
                "회 · 실거래·가상매매 성과 별도 집계",12);
            risk.setTextColor(PremiumUi.MUTED);
            rsiCard.addView(risk);
            content.addView(rsiCard,new LinearLayout.LayoutParams(-1,-2));
        }

    }

    private void aiFrameCard(LinearLayout parent,JSONObject frame){
        LinearLayout tile=card();
        tile.setPadding(dp(12),dp(10),dp(12),dp(12));
        JSONObject diagnosis=frame.optJSONObject("diagnosis");
        if(diagnosis==null)diagnosis=new JSONObject();

        LinearLayout heading=new LinearLayout(this);
        heading.setOrientation(LinearLayout.HORIZONTAL);
        heading.setGravity(Gravity.CENTER_VERTICAL);
        TextView frameName=text(frame.optString("label","전략"),23);
        frameName.setTypeface(null,Typeface.BOLD);
        heading.addView(frameName,new LinearLayout.LayoutParams(0,dp(37),1));
        String confidence=diagnosis.optString("confidence","검증 중");
        TextView status=text(confidence,13);
        status.setTextColor(Color.rgb(236,196,128));
        status.setPadding(dp(6),dp(3),dp(6),dp(3));
        status.setBackground(bg(PremiumUi.SURFACE_HIGH,PremiumUi.LINE,8));
        heading.addView(status);
        tile.addView(heading);

        LinearLayout measures=new LinearLayout(this);
        measures.setOrientation(LinearLayout.HORIZONTAL);
        aiStatistic(measures,"관측 종목",
            number(Math.max(frame.optInt("entries",0),diagnosis.optInt("sample_n",0))),
            Color.rgb(192,220,246));
        aiStatistic(measures,"종료 거래",
            number(frame.optInt("closed",0)),Color.rgb(96,219,184));
        LinearLayout.LayoutParams measuresLp=new LinearLayout.LayoutParams(-1,dp(70));
        measuresLp.setMargins(0,dp(4),0,dp(7));
        tile.addView(measures,measuresLp);

        // Detailed source coverage remains in AI SQLite/ZIP, not user-facing findings.
        aiFinding(tile,"01  손실 선행조건",
            diagnosis.optString("cause","손실의 선행조건 비교 중"),
            Color.rgb(252,152,165),false);
        aiFinding(tile,"02  반복 하락패턴",
            diagnosis.optString("decline","종목별 하락 전 공통조건 분석 중"),
            Color.rgb(248,187,135),false);
        aiFinding(tile,"03  반복 상승패턴",
            diagnosis.optString("rise","종목별 상승 전 공통조건 분석 중"),
            Color.rgb(103,222,184),false);
        aiFinding(tile,"04  개선 전략",
            diagnosis.optString("recommendation","현재 전략 유지 · 비교표본 추가 확보"),
            Color.rgb(126,199,255),true);

        JSONObject effect=diagnosis.optJSONObject("effect");
        if(effect!=null&&effect.has("delta_pp")&&!effect.isNull("delta_pp")){
            aiTitle(tile,"정량 개선효과 · 과거 거래 비교",12);
            AiReturnCompareV040 chart=new AiReturnCompareV040(this);
            chart.setResult(effect);
            tile.addView(chart,new LinearLayout.LayoutParams(-1,dp(89)));
            TextView summary=text(
                String.format(Locale.KOREA,"%+.2f%%p",effect.optDouble("delta_pp"))+
                "  ·  손익기록 "+effect.optInt("sample_n",0)+"건 비교",18);
            summary.setTypeface(null,Typeface.BOLD);
            summary.setTextColor(effect.optDouble("delta_pp",0)>=0?
                Color.rgb(99,223,183):Color.rgb(247,147,157));
            summary.setPadding(0,dp(5),0,dp(2));
            tile.addView(summary);
        }
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.setMargins(0,0,0,dp(8));
        parent.addView(tile,lp);
    }

    private void renderAiAnalysis(){
        final String scope=aiScope();
        LinearLayout header=card();
        header.setPadding(dp(14),dp(11),dp(14),dp(11));
        TextView sub=text("AI 전략 분석",16);
        sub.setTextColor(PremiumUi.MUTED);
        header.addView(sub);
        TextView title=text(scope.endsWith("/trend")?
            ("stock".equals(market)?"주식":"코인")+" · 마켓트렌드":
            scopeTitle(market,strategy),26);
        title.setTypeface(null,Typeface.BOLD);
        title.setPadding(0,dp(3),0,dp(7));
        header.addView(title);
        LinearLayout controls=new LinearLayout(this);
        controls.setOrientation(LinearLayout.HORIZONTAL);
        Button start=button(aiAnalysisRunning?"분석 중":"분석 시작",false,this::runAiAnalysis);
        start.setTextSize(16);
        start.setEnabled(!aiAnalysisRunning);
        controls.addView(start,new LinearLayout.LayoutParams(0,dp(51),1));
        Button export=button("분석 추출 ZIP",false,this::requestAiEvidenceExport);
        export.setTextSize(15);
        export.setEnabled(!aiAnalysisRunning&&
            scope.equals(aiAnalysisScope)&&aiAnalysisReport!=null);
        LinearLayout.LayoutParams exLp=new LinearLayout.LayoutParams(0,dp(51),1);
        exLp.setMargins(dp(8),0,0,0);
        controls.addView(export,exLp);
        header.addView(controls,new LinearLayout.LayoutParams(-1,dp(51)));
        content.addView(header);

        if(aiAnalysisRunning&&scope.equals(aiAnalysisScope)){
            LinearLayout pending=card();
            TextView msg=text("현재 연구자료 분석 중",18);
            pending.addView(msg);
            ProgressBar progress=new ProgressBar(this);
            LinearLayout.LayoutParams plp=new LinearLayout.LayoutParams(-1,dp(6));
            plp.setMargins(0,dp(12),0,0);
            pending.addView(progress,new LinearLayout.LayoutParams(-1,dp(35)));
            content.addView(pending);
            return;
        }
        if(!scope.equals(aiAnalysisScope)||aiAnalysisReport==null){
            LinearLayout emptyBox=card();
            TextView nothing=text(aiAnalysisError.isEmpty()?
                "이 전략의 분석을 시작하세요":aiAnalysisError,18);
            nothing.setTextColor(PremiumUi.MUTED);
            emptyBox.addView(nothing);
            content.addView(emptyBox);
            return;
        }
        JSONObject report=aiAnalysisReport;
        if(!scope.equals(report.optString("scope","")))return;

        if("trend".equals(strategy))addTrendResearchCard(report);
        AiEvidenceFlowV046 flow=new AiEvidenceFlowV046(this);
        flow.setReport(report);
        LinearLayout.LayoutParams visualLp=new LinearLayout.LayoutParams(-1,dp(159));
        visualLp.setMargins(0,dp(8),0,dp(9));
        content.addView(flow,visualLp);

        JSONArray frames=report.optJSONArray("frames");
        if(frames==null||frames.length()==0)return;
        boolean sideBySide=getResources().getConfiguration().screenWidthDp>=720;
        LinearLayout row=null;
        for(int i=0;i<frames.length();i++){
            JSONObject item=frames.optJSONObject(i);
            if(item==null)continue;
            if(!sideBySide){
                aiFrameCard(content,item);
            }else{
                if(i%2==0){
                    row=new LinearLayout(this);
                    row.setOrientation(LinearLayout.HORIZONTAL);
                    content.addView(row,new LinearLayout.LayoutParams(-1,-2));
                }
                LinearLayout wrapper=new LinearLayout(this);
                wrapper.setOrientation(LinearLayout.VERTICAL);
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1);
                if(i%2==1)lp.setMargins(dp(7),0,0,0);
                row.addView(wrapper,lp);
                aiFrameCard(wrapper,item);
            }
        }
    }

    private void renderResearch(){
        // Exactly one research UI for AT, MA, Trend, CLOSE and GMO. Trend
        // has its OWN tab and cannot be selected from AT/MA research.

        String filter=activeHistoryFilter();
        String scope="gmo".equals(filter)||"close".equals(filter)?filter:strategy;
        // Each research tab has its own cohort. The 'all timeframe'
        // filter must not merge AT/MA with independent Trend.
        boolean combined="all".equals(filter)&&
            !("ma".equals(strategy)||"at".equals(strategy)||
              "general".equals(strategy)||"trend".equals(strategy));
        Stats st=stats(market,scope);
        JSONObject rs=research(market,scope);
        java.util.ArrayList<HistoryRow> entries=
            new java.util.ArrayList<>(selectedHistory("research"));
        // AT/MA research never renders the independent Market Trend cohort,
        // even through the 'all' filter or legacy MT43 parent-wallet rows.
        if("at".equals(strategy)||"general".equals(strategy)||"ma".equals(strategy)){
            entries.removeIf(x->!"ma".equals(strategy)&&isTrendRow(x.row));
            entries.removeIf(x->!strategy.equals(x.source));
        }
        if("ma".equals(strategy)&&showLegacyMaArchive)
            entries=legacyMaRows("research");
        String queryId="research/"+market+"/"+scope+
            (showLegacyMaArchive?"/historical":"");
        ColumnQueryV036 researchQuery=tableQuery(queryId,
            "name","strategy","when","score","outcome","reason","buy","sell");
        filterAndSortHistory(entries,researchQuery,this::researchListValues);
        String gridKey=combined?market+"/all":market+"/"+scope;
        ResearchScoreGrid grid=uiSnapshot.researchGrids.get(gridKey);
        if(grid==null)grid=new ResearchScoreGrid();
        ResearchScoreGrid.Cell tally=grid.totals();

        LinearLayout head=new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);head.setGravity(Gravity.CENTER_VERTICAL);
        head.addView(historyFilterButton(),new LinearLayout.LayoutParams(dp(116),dp(42)));
        TextView h=text("리서치 · "+entries.size(),18);
        h.setTypeface(null,Typeface.BOLD);
        head.addView(h,new LinearLayout.LayoutParams(0,dp(42),1));
        if("ma".equals(strategy)){
            Button old=legacyMaButton();
            old.setTextSize(11);
            head.addView(old,new LinearLayout.LayoutParams(dp(82),dp(38)));
        }
        Button export=button("현재 ZIP",false,()->exportResearch(st));
        export.setTextSize(13);head.addView(export,new LinearLayout.LayoutParams(dp(92),dp(38)));
        content.addView(head,new LinearLayout.LayoutParams(-1,dp(44)));

        // Each strategy keeps its existing independent ZIP button above.
        // These three additional actions export every original SQLite/JSON
        // for the selected MARKET group, not only the 3,000-row screen preview.
        LinearLayout bundleButtons=new LinearLayout(this);
        bundleButtons.setOrientation(LinearLayout.HORIZONTAL);
        bundleButtons.setPadding(0,dp(3),0,dp(7));
        Button stockAll=button("주식 통합 ZIP",false,()->requestCombinedResearch("stock"));
        Button coinAll=button("코인 통합 ZIP",false,()->requestCombinedResearch("coin"));
        Button every=button("프로그램 전체 ZIP",false,()->requestCombinedResearch("all"));
        stockAll.setTextSize(11);coinAll.setTextSize(11);every.setTextSize(11);
        bundleButtons.addView(stockAll,new LinearLayout.LayoutParams(0,dp(42),1));
        LinearLayout.LayoutParams groupLp=new LinearLayout.LayoutParams(0,dp(42),1);
        groupLp.setMargins(dp(4),0,dp(4),0);
        bundleButtons.addView(coinAll,groupLp);
        bundleButtons.addView(every,new LinearLayout.LayoutParams(0,dp(42),1));
        content.addView(bundleButtons,new LinearLayout.LayoutParams(-1,dp(52)));

        String loadStatus=rs.optString("load_status","");
        boolean researchReadFailed="ERROR".equals(loadStatus)||
            "QUERY_RETURNED_ZERO".equals(loadStatus)||
            "DB_MISSING".equals(loadStatus)||
            "TABLE_MISSING".equals(loadStatus)||
            "READ_ERROR".equals(loadStatus)||
            "ACCOUNT_STATE_MISSING".equals(loadStatus);
        int loaded=rs.optInt("loaded_items",st.research.length());
        int sourceCount=rs.optInt("source_total",-1);
        boolean partial=sourceCount>=0&&sourceCount>loaded;
        String sourceState=researchReadFailed?"오류":
            partial?"일부조회":
            "OK".equals(loadStatus)?"완료":"미완료";
        TextView origin=text("연구원장  "+sourceState+
            (partial?" · 화면은 최근 기록, 전체 원본은 ZIP에 포함":""),12);
        origin.setTextColor(researchReadFailed?Color.rgb(255,119,133):
            partial?Color.rgb(253,195,111):
            "완료".equals(sourceState)?Color.rgb(85,225,170):PremiumUi.MUTED);
        origin.setPadding(dp(2),dp(3),dp(2),dp(8));
        content.addView(origin);

        double actualRate=tally.actualRate(),virtualRate=tally.virtualRate();
        LinearLayout summary=new LinearLayout(this);summary.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout actualCard=card();DonutMetricView actual=new DonutMetricView(this);
        actual.setMetric("실제 확인도달 비중",tally.actualConfirmedShare(),
            pct(tally.actualConfirmedShare()));
        actualCard.addView(actual,new LinearLayout.LayoutParams(-1,dp(93)));
        TextView a=text(tally.actualHit+"/"+tally.actualCount+
            "  · 판정보류 "+tally.actualPending,12);
        a.setGravity(Gravity.CENTER);actualCard.addView(a,new LinearLayout.LayoutParams(-1,dp(21)));
        summary.addView(actualCard,new LinearLayout.LayoutParams(0,dp(131),1));
        LinearLayout virtualCard=card();DonutMetricView v=new DonutMetricView(this);
        v.setMetric("가상 확인도달 비중",tally.virtualConfirmedShare(),
            pct(tally.virtualConfirmedShare()));
        virtualCard.addView(v,new LinearLayout.LayoutParams(-1,dp(93)));
        TextView vCounts=text(tally.virtualHit+"/"+tally.virtualEntered+
            "  · 판정보류 "+tally.virtualPending,12);
        vCounts.setGravity(Gravity.CENTER);
        virtualCard.addView(vCounts,new LinearLayout.LayoutParams(-1,dp(21)));
        LinearLayout.LayoutParams vp=new LinearLayout.LayoutParams(0,dp(131),1);
        vp.setMargins(dp(8),0,0,0);summary.addView(virtualCard,vp);
        content.addView(summary,new LinearLayout.LayoutParams(-1,dp(131)));

        LinearLayout kpis=new LinearLayout(this);kpis.setOrientation(LinearLayout.HORIZONTAL);
        addKpi(kpis,"전체 신호",String.valueOf(tally.signals));
        addKpi(kpis,"실제",String.valueOf(tally.actualCount));
        addKpi(kpis,"가상",String.valueOf(tally.virtualEntered));
        addKpi(kpis,"미진입",String.valueOf(tally.virtualNotEntered));
        LinearLayout.LayoutParams klp=new LinearLayout.LayoutParams(-1,dp(68));
        klp.setMargins(0,dp(7),0,0);content.addView(kpis,klp);

        TextView section=text("시간봉 × 점수대  |  달성 확인 건수 / 진입종목 · 실제·가상 열 더블탭",17);
        section.setTypeface(null,Typeface.BOLD);
        section.setTextColor(Color.rgb(207,226,247));
        section.setPadding(dp(2),dp(9),dp(2),dp(5));content.addView(section);

        String[] frames=combined
            ?("stock".equals(market)
                ?new String[]{"5m","30m","60m","day","gmo","close"}
                :new String[]{"5m","30m","60m","day"})
            :StrategyDashboardScope.showFrameCharts(scope)
                ?("trend".equals(scope)
                    ?new String[]{"30m","60m","day"}
                    :new String[]{"5m","30m","60m","day"})
                :new String[]{scope};
        boolean matrixColumns=getResources().getConfiguration().screenWidthDp>=720;
        LinearLayout matrixPair=null;
        int matrixInRow=0,maxRowHeight=0;
        for(String tf:frames){
            if(!combined&&HistorySelection.frame(filter).length()>0
                &&!HistorySelection.frame(filter).equals(tf))continue;
            String label="gmo".equals(tf)?"수급매매":"close".equals(tf)?"종가베팅":tfLabel(tf);
            ResearchScoreMatrixView matrix=new ResearchScoreMatrixView(this);
            matrix.setGrid(grid,tf,label);
            matrix.setOnBandDoubleTapListener((matrixFrame,scoreBand,entrySide)->
                showResearchBandPopup(matrixFrame,scoreBand,entrySide));
            int height=grid.cell(tf,ResearchScoreGrid.NO_SCORE).signals>0?246:218;
            matrix.setContentDescription(label+" 점수대별 실제·가상 목표도달률");
            if(!matrixColumns){
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(height));
                lp.setMargins(0,dp(5),0,0);content.addView(matrix,lp);
                continue;
            }
            if(matrixPair==null||matrixInRow==2){
                matrixPair=new LinearLayout(this);
                matrixPair.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams pairParams=new LinearLayout.LayoutParams(-1,dp(height));
                pairParams.setMargins(0,dp(5),0,0);
                content.addView(matrixPair,pairParams);
                matrixInRow=0;maxRowHeight=height;
            }
            LinearLayout.LayoutParams itemParams=new LinearLayout.LayoutParams(0,-1,1);
            if(matrixInRow>0)itemParams.setMargins(dp(6),0,0,0);
            matrixPair.addView(matrix,itemParams);
            matrixInRow++;
            if(height>maxRowHeight){
                maxRowHeight=height;
                LinearLayout.LayoutParams params=(LinearLayout.LayoutParams)matrixPair.getLayoutParams();
                params.height=dp(height);matrixPair.setLayoutParams(params);
            }
        }

        LinearLayout researchHead=new LinearLayout(this);
        researchHead.setOrientation(LinearLayout.HORIZONTAL);
        researchHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView recent=text("개별 연구 판단 근거 · "+entries.size()+"건",16);
        recent.setTypeface(null,Typeface.BOLD);
        recent.setPadding(dp(2),dp(7),0,dp(4));
        researchHead.addView(recent,new LinearLayout.LayoutParams(0,dp(43),1));
        Button rfilter=button("정렬·필터",false,()->
            tableOptionsDialog(queryId,researchQuery,this::render));
        rfilter.setTextSize(11);
        researchHead.addView(rfilter,new LinearLayout.LayoutParams(dp(84),dp(37)));
        content.addView(researchHead,new LinearLayout.LayoutParams(-1,dp(45)));
        if(entries.isEmpty()){
            empty("이 전략의 연구기록 없음 · 원본 건수와 로딩상태 확인");
            return;
        }
        int first=historyStart("research",entries.size());
        int last=HistoryPager.end(first,entries.size());
        addHistoryPager("research",entries.size());
        for(int i=first;i<last;i++){
            HistoryRow item=entries.get(i);
            JSONObject row=item.row;if(row==null)continue;
            LinearLayout panel=card();
            LinearLayout title=new LinearLayout(this);title.setOrientation(LinearLayout.HORIZONTAL);
            TextView symbol=text(nameOf(row)+btcTag(row)+" · "+HistorySelection.strategyTag(item.source,item.frame),14);
            symbol.setTypeface(null,Typeface.BOLD);
            bindSymbolFourTap(symbol,row,market);
            title.addView(symbol,new LinearLayout.LayoutParams(0,dp(26),1));
            double sc=num(row,"score","original_score","gmo_score_at_signal");
            TextView score=text(finite(sc)?number(sc):"—",19);
            score.setTextColor(Color.rgb(252,193,99));score.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            title.addView(score,new LinearLayout.LayoutParams(dp(66),dp(26)));
            panel.addView(title,new LinearLayout.LayoutParams(-1,dp(29)));

            // The old research rows attached every status, reason and observation
            // as a left-aligned full-width sentence. Use three genuine weighted
            // information columns to occupy the landscape display instead.
            boolean wideEvidence=getResources().getConfiguration().screenWidthDp>=720;
            LinearLayout researchEvidenceColumns=new LinearLayout(this);
            researchEvidenceColumns.setOrientation(wideEvidence?
                LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
            LinearLayout identityCol=new LinearLayout(this);identityCol.setOrientation(LinearLayout.VERTICAL);
            LinearLayout reasonCol=new LinearLayout(this);reasonCol.setOrientation(LinearLayout.VERTICAL);
            LinearLayout observedCol=new LinearLayout(this);observedCol.setOrientation(LinearLayout.VERTICAL);
            String outcome=row.optString("outcome","");
            if(outcome.isEmpty()){Boolean reached=target(row);
                outcome=reached==null?"PENDING":reached?"HIT":"MISS";}
            boolean actualEntry=bool(row,"bought");
            boolean unselected=bool(row,"unselected")||
                row.optString("entry_status","").contains("UNSELECTED");
            String tag=actualEntry?"실거래":unselected?"불채택":"PAPER";
            String outcomeKo="HIT".equals(outcome)?
                (actualEntry?"1차 매도 확인":"가상 목표관측"):
                "MISS".equals(outcome)?
                (actualEntry?"목표 미체결 종료":"가상 목표미도달"):"후속 관측 중";
            TextView status=text(tag+" · "+outcomeKo+"\n신호 "+timeOf(row,item.source),13);
            status.setTextColor("HIT".equals(outcome)?Color.rgb(62,224,181):
                "MISS".equals(outcome)?Color.rgb(255,119,133):Color.rgb(255,194,91));
            status.setMaxLines(5);
            identityCol.addView(status);
            String basis=reasonOf(row);
            TextView detail=text("판단근거\n"+basis,13);
            detail.setTextColor(Color.rgb(177,199,223));
            detail.setMaxLines(4);
            reasonCol.addView(detail);
            int ranked=row.optInt("origin_rank",0);
            if(unselected&&ranked>0){
                int peers=row.optInt("cohort_size",0);
                TextView rankText=text("상대 순위  "+ranked+
                    (peers>0?" / "+peers:"")+"  ·  "+row.optString("unselected_reason",""),12);
                rankText.setTextColor(Color.rgb(250,202,125));
                rankText.setMaxLines(3);
                reasonCol.addView(rankText);
            }

            double entry=num(row,"buy_price","virtual_buy_price","limit_price","official_d1_open");
            double targetPrice=num(row,"first_target","target","observed_target_price");
            String entryText=finite(entry)&&entry>0?WonFormat.price(entry):"미기록";
            String goalText=finite(targetPrice)&&targetPrice>0?WonFormat.price(targetPrice):"미기록";
            TextView priceFacts=text("매수·기준가 "+entryText+"  |  목표·관측가 "+goalText,12);
            priceFacts.setTextColor(Color.rgb(167,196,220));
            priceFacts.setMaxLines(3);
            observedCol.addView(priceFacts);
            // These measurements are EXE-observed price excursions, not P&L.
            double maxObs=num(row,"observed_max_gain_pct","observed_mfe_pct");
            double minObs=num(row,"observed_min_gain_pct","observed_mae_pct");
            double finalObs=num(row,"observed_return_pct");
            if(!finite(maxObs)&&finite(finalObs))maxObs=finalObs;
            if(!finite(minObs)&&finite(finalObs))minObs=finalObs;
            if(finite(maxObs)||finite(minObs)){
                TextView observed=text("후속 관측  최고 "+signedPct(maxObs)+
                    "  /  최저 "+signedPct(minObs),12);
                observed.setTextColor(Color.rgb(188,209,227));
                observed.setMaxLines(3);
                observedCol.addView(observed);
                TradeRangeView range=new TradeRangeView(this,minObs,maxObs);
                observedCol.addView(range,new LinearLayout.LayoutParams(-1,dp(25)));
            }
            // Only originally recorded position/fill timestamps prove a trade.
            Object buyAt=firstValue(row,"buy_at");
            if(actualEntry&&buyAt!=null){
                TextView bought=text("실거래 매수"+
                    " · "+researchMoment(buyAt),12);
                bought.setTextColor(PremiumUi.MUTED);
                identityCol.addView(bought);
            }
            Object sellAt=firstValue(row,"sell_at");
            if(actualEntry&&sellAt!=null&&!row.optString("sell_evidence","").isEmpty()){
                TextView sold=text("실거래 매도"+
                    " · "+researchMoment(sellAt),12);
                sold.setTextColor(PremiumUi.MUTED);observedCol.addView(sold);
                TextView exit=text("매도 원인 · "+tradeReasonOf(row,"매도"),12);
                exit.setTextColor(PremiumUi.TEXT);exit.setMaxLines(3);
                observedCol.addView(exit);
            }
            if(wideEvidence){
                researchEvidenceColumns.addView(identityCol,
                    new LinearLayout.LayoutParams(0,-2,1.25f));
                LinearLayout.LayoutParams reasonWeight=
                    new LinearLayout.LayoutParams(0,-2,1.55f);
                reasonWeight.setMargins(dp(9),0,0,0);
                researchEvidenceColumns.addView(reasonCol,reasonWeight);
                LinearLayout.LayoutParams observedWeight=
                    new LinearLayout.LayoutParams(0,-2,1.65f);
                observedWeight.setMargins(dp(9),0,0,0);
                researchEvidenceColumns.addView(observedCol,observedWeight);
            }else{
                researchEvidenceColumns.addView(identityCol,new LinearLayout.LayoutParams(-1,-2));
                researchEvidenceColumns.addView(reasonCol,new LinearLayout.LayoutParams(-1,-2));
                researchEvidenceColumns.addView(observedCol,new LinearLayout.LayoutParams(-1,-2));
            }
            panel.addView(researchEvidenceColumns,new LinearLayout.LayoutParams(-1,-2));
            LinearLayout.LayoutParams itemLp=new LinearLayout.LayoutParams(-1,-2);
            itemLp.setMargins(0,0,0,dp(6));content.addView(panel,itemLp);
        }
        addHistoryPager("research",entries.size());
    }

    private Map<String,String> scoreListValues(HistoryRow item){
        JSONObject x=item.row;
        Map<String,String> out=new HashMap<>();
        out.put("name",nameOf(x));
        out.put("strategy",HistorySelection.strategyTag(item.source,item.frame));
        out.put("score",Double.toString(num(x,"score","diverse_11_score","gmo_score_at_signal")));
        out.put("decision",x.optString("decision",
            x.optString("status",x.optString("verdict",""))));
        out.put("reason",reasonOf(x));
        out.put("when",timeOf(x,item.source));
        return out;
    }

    private void renderScores(){
        JSONObject rs=research(market,strategy);
        JSONArray items=rs.optJSONArray("score_items");if(items==null)items=rs.optJSONArray("items");if(items==null)items=new JSONArray();
        java.util.ArrayList<HistoryRow> scoreRows=new java.util.ArrayList<>();
        for(int i=0;i<items.length();i++){
            JSONObject x=items.optJSONObject(i);
            if(x!=null)scoreRows.add(new HistoryRow(x,strategy,timeFrameOf(x),rowTimestamp(x)));
        }
        String tableId="scores/"+market+"/"+strategy;
        ColumnQueryV036 query=tableQuery(tableId,
            "name","strategy","score","decision","reason","when");
        filterAndSortHistory(scoreRows,query,this::scoreListValues);
        LinearLayout scoreHead=new LinearLayout(this);
        scoreHead.setOrientation(LinearLayout.HORIZONTAL);
        scoreHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView h=text(strategyName(market,strategy)+" · 엔진 점수 비교",20);
        h.setTypeface(null,Typeface.BOLD);
        scoreHead.addView(h,new LinearLayout.LayoutParams(0,dp(43),1));
        Button sort=button("정렬·필터",false,()->
            tableOptionsDialog(tableId,query,this::render));
        sort.setTextSize(11);
        scoreHead.addView(sort,new LinearLayout.LayoutParams(dp(86),dp(37)));
        content.addView(scoreHead,new LinearLayout.LayoutParams(-1,dp(45)));

        LinearLayout k=card();LinearLayout kr=new LinearLayout(this);kr.setOrientation(LinearLayout.HORIZONTAL);
        addMini(kr,"후보",String.valueOf(items.length()));
        int hi=0,mid=0,low=0;for(int i=0;i<items.length();i++){JSONObject x=items.optJSONObject(i);double sc=x==null?Double.NaN:num(x,"score","diverse_11_score","gmo_score_at_signal");if(!finite(sc))continue;if(sc>=61)hi++;else if(sc>=41)mid++;else low++;}
        addMini(kr,"61점+",String.valueOf(hi));addMini(kr,"41~60",String.valueOf(mid));addMini(kr,"40점↓",String.valueOf(low));k.addView(kr);content.addView(k,new LinearLayout.LayoutParams(-1,dp(78)));
        if(scoreRows.isEmpty()){
            empty("점수 비교 기록 없음 / 필터 조건을 확인하십시오.");return;
        }
        int first=historyStart("scores",scoreRows.size()),
            last=HistoryPager.end(first,scoreRows.size());
        addHistoryPager("scores",scoreRows.size());
        for(int i=first;i<last;i++){
            JSONObject r=scoreRows.get(i).row;if(r==null)continue;LinearLayout c=card();
            LinearLayout hr=new LinearLayout(this);hr.setOrientation(LinearLayout.HORIZONTAL);
            TextView n=text(nameOf(r),16);n.setTypeface(null,Typeface.BOLD);bindSymbolFourTap(n,r,market);hr.addView(n,new LinearLayout.LayoutParams(0,dp(28),1));
            double sc=num(r,"score","diverse_11_score","gmo_score_at_signal");TextView sv=text(finite(sc)?number(sc)+"점":"점수 미기록",15);sv.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);sv.setTextColor(Color.rgb(255,201,94));hr.addView(sv,new LinearLayout.LayoutParams(dp(110),dp(28)));c.addView(hr);
            String dec=r.optString("decision",r.optString("status",r.optString("verdict","판정 미기록")));
            TextView d=text("판정  "+dec+"\n"+refLabel()+" "+timeOf(r),12);
            d.setTextColor(Color.rgb(153,175,201));d.setMaxLines(4);
            TextView why=text("판단 근거  "+reasonOf(r),12);
            why.setTextColor(Color.rgb(184,201,221));why.setMaxLines(4);
            LinearLayout scoreCandidateColumns=new LinearLayout(this);
            boolean wideScore=getResources().getConfiguration().screenWidthDp>=700;
            scoreCandidateColumns.setOrientation(wideScore?
                LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
            scoreCandidateColumns.addView(d,new LinearLayout.LayoutParams(
                wideScore?0:-1,-2,wideScore?1.2f:0f));
            LinearLayout.LayoutParams reasonLp=new LinearLayout.LayoutParams(
                wideScore?0:-1,-2,wideScore?1.9f:0f);
            if(wideScore)reasonLp.setMargins(dp(10),0,0,0);
            scoreCandidateColumns.addView(why,reasonLp);
            c.addView(scoreCandidateColumns,new LinearLayout.LayoutParams(-1,-2));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,0,0,dp(6));content.addView(c,lp);
        }
        addHistoryPager("scores",scoreRows.size());
    }

    private void appendErrorItems(JSONArray out,JSONObject bucket){
        if(bucket==null)return;JSONArray items=bucket.optJSONArray("items");if(items==null)return;
        for(int i=0;i<items.length();i++)if(items.optJSONObject(i)!=null)out.put(items.optJSONObject(i));
    }

    private boolean errorForMarket(JSONObject r,String m){
        if(r==null)return false;String x=r.toString().toLowerCase(Locale.ROOT);
        boolean stock=x.contains("stock")||x.contains("kiwoom")||x.contains("gmo")||x.contains("close")||x.contains("cw")||x.contains("0b")||x.contains("0d");
        boolean coin=x.contains("coin")||x.contains("upbit")||x.contains("myorder")||x.contains("myasset");
        if(!stock&&!coin)return true;
        return "stock".equals(m)?stock:coin;
    }

    private JSONArray marketErrors(){
        JSONArray raw=new JSONArray();
        if("stock".equals(market)){
            appendErrorItems(raw,record("stockSharedErrors"));
            appendErrorItems(raw,record("stockAtErrors"));
            appendErrorItems(raw,record("stockCwErrors"));
        }else{
            appendErrorItems(raw,record("coinSharedErrors"));
            appendErrorItems(raw,record("coinGeneralErrors"));
            appendErrorItems(raw,record("coinMaErrors"));
        }
        JSONObject c=copyCache();
        JSONObject localRecords=c.optJSONObject("local_records");
        JSONObject audits=localRecords==null?null:
            localRecords.optJSONObject("market_trend_audit_errors");
        JSONArray auditRows=audits==null?null:audits.optJSONArray(market);
        if(auditRows!=null)for(int i=0;i<auditRows.length();i++){
            JSONObject a=auditRows.optJSONObject(i);
            if(a!=null)raw.put(a);
        }
        // V075: original GMO scan decisions, existing GMO issues and original
        // CLOSE research/entry blocks were persisted, but never reached the
        // unified error history. No duplicate execution or strategy writes.
        JSONObject entryAudit=localRecords==null?null:
            localRecords.optJSONObject("entry_failure_audit");
        JSONArray noEntries=entryAudit==null?null:entryAudit.optJSONArray(market);
        if(noEntries!=null)for(int i=0;i<noEntries.length();i++){
            JSONObject a=noEntries.optJSONObject(i);
            if(a!=null)raw.put(a);
        }
        JSONArray run=c.optJSONArray("runtime_diagnostics");
        if(run!=null)for(int i=0;i<run.length();i++){JSONObject r=run.optJSONObject(i);if(errorForMarket(r,market))raw.put(r);}
        JSONObject py=c.optJSONObject("strategy_runtime");JSONArray pe=py==null?null:py.optJSONArray("errors");
        if(pe!=null)for(int i=0;i<pe.length();i++){JSONObject r=pe.optJSONObject(i);if(errorForMarket(r,market))raw.put(r);}
        java.util.HashSet<String> seen=new java.util.HashSet<>();JSONArray out=new JSONArray();
        for(int i=0;i<raw.length();i++){JSONObject r=raw.optJSONObject(i);if(r==null)continue;String key=r.toString();if(seen.add(key))out.put(r);}
        return out;
    }

    private Map<String,String> errorListValues(HistoryRow item){
        JSONObject r=item.row;
        Map<String,String> out=new HashMap<>();
        out.put("stage",r.optString("stage",
            r.optString("error_type",r.optString("code","오류"))));
        out.put("reason",r.optString("message",r.optString("detail","")));
        out.put("when",formatKst(r.opt("at")));
        out.put("status",r.optString("status",r.optString("result","ERROR")));
        return out;
    }

    private void renderErrors(){
        JSONArray all=marketErrors();
        java.util.ArrayList<HistoryRow> errorRows=new java.util.ArrayList<>();
        for(int i=0;i<all.length();i++){
            JSONObject r=all.optJSONObject(i);
            if(r!=null)errorRows.add(new HistoryRow(r,"errors","",rowTimestamp(r)));
        }
        String tableId="errors/"+market;
        ColumnQueryV036 query=tableQuery(tableId,
            "stage","reason","when","status");
        filterAndSortHistory(errorRows,query,this::errorListValues);
        LinearLayout errorsHead=new LinearLayout(this);
        errorsHead.setOrientation(LinearLayout.HORIZONTAL);
        errorsHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView h=text(("stock".equals(market)?"주식":"코인")+
            " 오류이력 · "+errorRows.size(),18);
        h.setTypeface(null,Typeface.BOLD);
        errorsHead.addView(h,new LinearLayout.LayoutParams(0,dp(44),1));
        Button filter=button("정렬·필터",false,()->
            tableOptionsDialog(tableId,query,this::render));
        filter.setTextSize(11);
        errorsHead.addView(filter,new LinearLayout.LayoutParams(dp(87),dp(37)));
        Button zip=button("오류 ZIP",false,this::requestErrorHistoryExport);
        zip.setTextSize(11);
        LinearLayout.LayoutParams zp=new LinearLayout.LayoutParams(dp(92),dp(37));
        zp.setMargins(dp(5),0,0,0);
        errorsHead.addView(zip,zp);
        content.addView(errorsHead,new LinearLayout.LayoutParams(-1,dp(45)));
        LinearLayout summary=new LinearLayout(this);summary.setOrientation(LinearLayout.HORIZONTAL);
        addKpi(summary,"전체",String.valueOf(all.length()));
        int auth=0,feed=0,order=0;
        for(int i=0;i<all.length();i++){JSONObject r=all.optJSONObject(i);String x=r==null?"":r.toString().toLowerCase(Locale.ROOT);if(x.contains("auth")||x.contains("token")||x.contains("key")||x.contains("oauth"))auth++;if(x.contains("websocket")||x.contains("feed")||x.contains("0b")||x.contains("0d"))feed++;if(x.contains("order")||x.contains("fill")||x.contains("체결")||x.contains("주문"))order++;}
        addKpi(summary,"인증",String.valueOf(auth));addKpi(summary,"실시간",String.valueOf(feed));addKpi(summary,"주문/체결",String.valueOf(order));content.addView(summary);
        if(errorRows.isEmpty()){
            empty(all.length()==0?"기록된 오류 없음":"필터 조건에 해당하는 오류 없음");
            return;
        }
        int first=historyStart("errors",errorRows.size()),
            last=HistoryPager.end(first,errorRows.size());
        addHistoryPager("errors",errorRows.size());
        for(int i=first;i<last;i++){
            JSONObject r=errorRows.get(i).row;if(r==null)continue;LinearLayout c=card();
            TextView n=text(r.optString("stage",
                r.optString("error_type",r.optString("code","오류 기록"))),13);
            n.setTypeface(null,Typeface.BOLD);n.setTextColor(Color.rgb(255,145,155));
            n.setMaxLines(3);
            TextView d=text(r.optString("message",r.optString("detail","상세 미기록")),12);
            d.setTextColor(Color.rgb(192,209,228));d.setMaxLines(5);
            TextView t=text(formatKst(r.opt("at")),11);
            t.setTextColor(Color.rgb(140,166,195));t.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
            LinearLayout errorHistoryColumns=new LinearLayout(this);
            boolean wideError=getResources().getConfiguration().screenWidthDp>=700;
            errorHistoryColumns.setOrientation(wideError?
                LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
            errorHistoryColumns.addView(n,new LinearLayout.LayoutParams(
                wideError?0:-1,-2,wideError?1.4f:0f));
            LinearLayout.LayoutParams detailLp=new LinearLayout.LayoutParams(
                wideError?0:-1,-2,wideError?2.6f:0f);
            if(wideError)detailLp.setMargins(dp(10),0,0,0);
            errorHistoryColumns.addView(d,detailLp);
            LinearLayout.LayoutParams timeLp=new LinearLayout.LayoutParams(
                wideError?0:-1,-2,wideError?1.1f:0f);
            if(wideError)timeLp.setMargins(dp(9),0,0,0);
            errorHistoryColumns.addView(t,timeLp);
            c.addView(errorHistoryColumns,new LinearLayout.LayoutParams(-1,-2));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(0,0,0,dp(7));content.addView(c,lp);
        }
        addHistoryPager("errors",errorRows.size());
    }

    private JSONObject defaultOperationSettings(){
        JSONObject root=new JSONObject();
        try{
            JSONObject stock=new JSONObject(),coin=new JSONObject();
            for(String stg:new String[]{"at","ma","trend"}){
                JSONObject frames=new JSONObject();
                for(String tf:("trend".equals(stg)
                    ?new String[]{"30m","60m","day"}
                    :new String[]{"5m","30m","60m","day"}))
                    frames.put(tf,new JSONObject().put("seed",2000000).put("max_positions",4));
                stock.put(stg,new JSONObject().put("frames",frames));
            }
            stock.put("close",new JSONObject().put("seed",2000000).put("max_positions",4));
            stock.put("gmo",new JSONObject().put("seed",2000000).put("max_positions",4));
            for(String stg:new String[]{"general","ma","trend"}){
                JSONObject frames=new JSONObject();
                for(String tf:("trend".equals(stg)
                    ?new String[]{"30m","60m","day"}
                    :new String[]{"5m","30m","60m","day"}))
                    frames.put(tf,new JSONObject().put("seed",2000000).put("max_positions",4));
                coin.put(stg,new JSONObject().put("frames",frames));
            }
            root.put("stock",stock).put("coin",coin);
        }catch(Exception ignored){}
        return root;
    }

    private JSONObject operationSettings(){
        // Latest explicitly saved UI values outrank a stale asynchronous engine snapshot.
        try{
            String raw=getSharedPreferences("unified_operation_v076",MODE_PRIVATE).getString("settings","");
            if(!raw.isEmpty())return new JSONObject(raw);
        }catch(Exception ignored){}
        try{
            JSONObject rt=copyCache().optJSONObject("strategy_runtime");
            JSONObject op=rt==null?null:rt.optJSONObject("operation");
            JSONObject settings=op==null?null:op.optJSONObject("settings");
            if(settings!=null&&settings.length()>0)return settings;
        }catch(Exception ignored){}
        try{
            String raw=getSharedPreferences("unified_operation_v074",MODE_PRIVATE).getString("settings","");
            if(!raw.isEmpty())return new JSONObject(raw);
        }catch(Exception ignored){}
        return defaultOperationSettings();
    }
    private void loadOperationDrafts(){
        if(operationDraftLoaded)return;
        operationDraftLoaded=true;
        try{
            String raw=getSharedPreferences("artitrade_operation_drafts_v1",MODE_PRIVATE).getString("values","{}");
            JSONObject obj=new JSONObject(raw);
            java.util.Iterator<String> it=obj.keys();
            while(it.hasNext()){String k=it.next();operationDraftValues.put(k,obj.optString(k,""));}
        }catch(Exception e){new RuntimeCrashStore(this).add("operation_draft_load",e);}
    }
    private void persistOperationDrafts(){
        try{
            JSONObject obj=new JSONObject();
            for(Map.Entry<String,String> entry:operationDraftValues.entrySet())obj.put(entry.getKey(),entry.getValue());
            getSharedPreferences("artitrade_operation_drafts_v1",MODE_PRIVATE).edit()
                .putString("values",obj.toString()).apply();
        }catch(Exception e){new RuntimeCrashStore(this).add("operation_draft_write",e);}
    }
    private String operationDraft(String key,String field,String fallback){
        loadOperationDrafts();
        String value=operationDraftValues.get(key+"."+field);
        return value==null?fallback:value;
    }
    private void trackOperationDraft(EditText field,String key){
        field.addTextChangedListener(new TextWatcher(){
            @Override public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            @Override public void onTextChanged(CharSequence s,int start,int before,int count){}
            @Override public void afterTextChanged(Editable text){
                operationDraftValues.put(key,text.toString());
                persistOperationDrafts();
            }
        });
    }
    private void clearSavedOperationDrafts(String selectedMarket){
        loadOperationDrafts();
        operationDraftValues.keySet().removeIf(key->key.startsWith(selectedMarket+"."));
        persistOperationDrafts();
    }

    private JSONObject operationPair(JSONObject settings,String m,String stg,String tf){
        JSONObject ms=settings.optJSONObject(m);JSONObject cfg=ms==null?null:ms.optJSONObject(stg);
        if(cfg==null)cfg=new JSONObject();
        if(tf!=null){
            JSONObject frames=cfg.optJSONObject("frames");
            JSONObject pair=frames==null?null:frames.optJSONObject(tf);
            if(pair!=null)return pair;
            // v0.7.4/0.7.5 migration: one strategy-level pair becomes each timeframe.
        }
        return cfg;
    }

    private EditText operationInput(String value,String hint){
        EditText e=new EditText(this);e.setText(value);e.setHint(hint);e.setSingleLine(true);
        e.setTextSize(15);e.setTextColor(Color.WHITE);e.setHintTextColor(Color.rgb(111,121,143));
        e.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        e.setBackground(bg(PremiumUi.SURFACE,PremiumUi.LINE,10));
        e.setPadding(dp(10),0,dp(10),0);return e;
    }

    private LinearLayout operationFrameCard(String m,String stg,String tf,JSONObject settings){
        JSONObject cfg=operationPair(settings,m,stg,tf);
        long seed=cfg.optLong("seed",2000000),maxp=cfg.optLong("max_positions",4);
        LinearLayout c=card();
        LinearLayout head=new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView tfv=text(tfLabel(tf),18);tfv.setTypeface(null,Typeface.BOLD);
        tfv.setTextColor(Color.rgb(218,214,255));
        head.addView(tfv,new LinearLayout.LayoutParams(0,dp(28),1));
        TextView acct=text("독립계좌",10);acct.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        acct.setTextColor(Color.rgb(113,123,145));
        head.addView(acct,new LinearLayout.LayoutParams(dp(64),dp(28)));
        c.addView(head);

        String key=m+"."+stg+"."+tf;
        // Previous cards stacked both fields vertically, leaving the right
        // half empty; align independent seed / max-hold controls side by side.
        LinearLayout operationFrameColumns=new LinearLayout(this);
        operationFrameColumns.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout seedBox=new LinearLayout(this);seedBox.setOrientation(LinearLayout.VERTICAL);
        TextView sl=text("운용시드",12);sl.setTextColor(Color.rgb(150,169,194));
        seedBox.addView(sl,new LinearLayout.LayoutParams(-1,dp(24)));
        EditText seedEdit=operationInput(
            operationDraft(key,"seed",String.valueOf(seed)),"2,000,000");
        trackOperationDraft(seedEdit,key+".seed");
        seedBox.addView(seedEdit,new LinearLayout.LayoutParams(-1,dp(43)));
        operationFrameColumns.addView(seedBox,new LinearLayout.LayoutParams(0,dp(70),1.7f));

        LinearLayout maxBox=new LinearLayout(this);maxBox.setOrientation(LinearLayout.VERTICAL);
        TextView ml=text("최대 보유",12);ml.setTextColor(Color.rgb(150,169,194));
        maxBox.addView(ml,new LinearLayout.LayoutParams(-1,dp(24)));
        EditText maxEdit=operationInput(
            operationDraft(key,"max_positions",String.valueOf(maxp)),"4");
        trackOperationDraft(maxEdit,key+".max_positions");
        maxBox.addView(maxEdit,new LinearLayout.LayoutParams(-1,dp(43)));
        LinearLayout.LayoutParams maxLp=new LinearLayout.LayoutParams(0,dp(70),1f);
        maxLp.setMargins(dp(8),0,0,0);
        operationFrameColumns.addView(maxBox,maxLp);
        c.addView(operationFrameColumns,new LinearLayout.LayoutParams(-1,dp(74)));
        operationFields.put(key,new EditText[]{seedEdit,maxEdit});
        return c;
    }

    private LinearLayout operationSingleCard(String m,String stg,String label,JSONObject settings){
        JSONObject cfg=operationPair(settings,m,stg,null);
        long seed=cfg.optLong("seed",2000000),maxp=cfg.optLong("max_positions",4);
        LinearLayout c=card();
        TextView n=text(label,18);n.setTypeface(null,Typeface.BOLD);n.setTextColor(Color.rgb(230,232,242));c.addView(n,new LinearLayout.LayoutParams(-1,dp(30)));
        TextView scope=text("단일 전략 계좌",11);scope.setTextColor(Color.rgb(117,128,151));scope.setPadding(0,0,0,dp(7));c.addView(scope);
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);
        String key=m+"."+stg;
        LinearLayout seedBox=new LinearLayout(this);seedBox.setOrientation(LinearLayout.VERTICAL);TextView sl=text("운용시드",11);sl.setTextColor(Color.rgb(137,147,169));seedBox.addView(sl,new LinearLayout.LayoutParams(-1,dp(23)));EditText seedEdit=operationInput(operationDraft(key,"seed",String.valueOf(seed)),"2,000,000");trackOperationDraft(seedEdit,key+".seed");seedBox.addView(seedEdit,new LinearLayout.LayoutParams(-1,dp(42)));row.addView(seedBox,new LinearLayout.LayoutParams(0,dp(68),2));
        LinearLayout maxBox=new LinearLayout(this);maxBox.setOrientation(LinearLayout.VERTICAL);TextView ml=text("최대 보유",11);ml.setTextColor(Color.rgb(137,147,169));maxBox.addView(ml,new LinearLayout.LayoutParams(-1,dp(23)));EditText maxEdit=operationInput(operationDraft(key,"max_positions",String.valueOf(maxp)),"4");trackOperationDraft(maxEdit,key+".max_positions");maxBox.addView(maxEdit,new LinearLayout.LayoutParams(-1,dp(42)));LinearLayout.LayoutParams mp=new LinearLayout.LayoutParams(0,dp(68),1);mp.setMargins(dp(8),0,0,0);row.addView(maxBox,mp);
        c.addView(row);
        operationFields.put(m+"."+stg,new EditText[]{seedEdit,maxEdit});
        return c;
    }

    private void addFrameOperationSection(String title,String m,String stg,JSONObject settings){
        TextView h=text(title,19);h.setTypeface(null,Typeface.BOLD);h.setTextColor(Color.rgb(224,226,236));h.setPadding(0,dp(18),0,dp(7));content.addView(h);
        String[] frames="trend".equals(stg)
            ?new String[]{"30m","60m","day"}
            :new String[]{"5m","30m","60m","day"};
        for(int row=0;row<(frames.length+1)/2;row++){
            LinearLayout line=new LinearLayout(this);line.setOrientation(LinearLayout.HORIZONTAL);
            for(int col=0;col<2;col++){
                if(row*2+col>=frames.length)break;
                String tf=frames[row*2+col];
                LinearLayout card=operationFrameCard(m,stg,tf,settings);
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(132),1);
                if(col>0)lp.setMargins(dp(8),0,0,0);line.addView(card,lp);
            }
            LinearLayout.LayoutParams rp=new LinearLayout.LayoutParams(-1,dp(132));if(row>0)rp.setMargins(0,dp(8),0,0);content.addView(line,rp);
        }
    }

    /** 1.2.5 (#250): wallet seed of a virtual-short strategy per time frame (the short loop moves seed and cash of all rules of that frame by the change). */
    private LinearLayout operationShortCard(String stg,String tf,JSONObject control){
        String kind=ShortControl.kindOf(stg);
        long seed=ShortControl.seed(control,kind,tf);
        LinearLayout c=card();
        LinearLayout head=new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView tfv=text(tfLabel(tf),18);tfv.setTypeface(null,Typeface.BOLD);
        tfv.setTextColor(Color.rgb(218,214,255));
        head.addView(tfv,new LinearLayout.LayoutParams(0,dp(28),1));
        TextView acct=text("가상 지갑",10);acct.setGravity(Gravity.RIGHT|Gravity.CENTER_VERTICAL);
        acct.setTextColor(Color.rgb(113,123,145));
        head.addView(acct,new LinearLayout.LayoutParams(dp(64),dp(28)));
        c.addView(head);
        String key="coin."+stg+"."+tf;
        TextView sl=text("운용시드",12);sl.setTextColor(Color.rgb(150,169,194));
        c.addView(sl,new LinearLayout.LayoutParams(-1,dp(24)));
        EditText seedEdit=operationInput(operationDraft(key,"seed",String.valueOf(seed)),"2,000,000");
        trackOperationDraft(seedEdit,key+".seed");
        c.addView(seedEdit,new LinearLayout.LayoutParams(-1,dp(43)));
        operationFields.put(key,new EditText[]{seedEdit});
        return c;
    }

    private void addShortOperationSection(String title,String stg){
        TextView h=text(title,19);h.setTypeface(null,Typeface.BOLD);h.setTextColor(Color.rgb(224,226,236));h.setPadding(0,dp(18),0,dp(7));content.addView(h);
        JSONObject control=ShortControl.read(this);
        for(int row=0;row<(ShortControl.FRAMES.length+1)/2;row++){
            LinearLayout line=new LinearLayout(this);line.setOrientation(LinearLayout.HORIZONTAL);
            for(int col=0;col<2;col++){
                if(row*2+col>=ShortControl.FRAMES.length)break;
                LinearLayout card=operationShortCard(stg,ShortControl.FRAMES[row*2+col],control);
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,dp(110),1);
                if(col>0)lp.setMargins(dp(8),0,0,0);line.addView(card,lp);
            }
            LinearLayout.LayoutParams rp=new LinearLayout.LayoutParams(-1,dp(110));if(row>0)rp.setMargins(0,dp(8),0,0);content.addView(line,rp);
        }
    }

    private long operationLong(EditText e,String label){
        long v=Long.parseLong(e.getText().toString().replace(",","").trim());
        if(label.contains("시드")){
            if(v<10000||v>2000000000L)throw new IllegalArgumentException(label+"는 1만원~20억원 범위");
        }else if(v<1||v>100)throw new IllegalArgumentException(label+"는 1~100 범위");
        return v;
    }

    private void saveOperationAll(){
        JSONObject all=operationSettings();
        try{
            JSONObject marketObj=all.optJSONObject(market);if(marketObj==null){marketObj=new JSONObject();all.put(market,marketObj);}
            if("stock".equals(market)){
                for(String stg:new String[]{"at","ma","trend"}){
                    JSONObject frames=new JSONObject();
                    for(String tf:("trend".equals(stg)
                        ?new String[]{"30m","60m","day"}
                        :new String[]{"5m","30m","60m","day"})){
                        EditText[] e=operationFields.get("stock."+stg+"."+tf);if(e==null)continue;
                        frames.put(tf,new JSONObject().put("seed",operationLong(e[0],"시드")).put("max_positions",operationLong(e[1],"최대보유")));
                    }
                    marketObj.put(stg,new JSONObject().put("frames",frames));
                }
                for(String stg:new String[]{"close","gmo"}){
                    EditText[] e=operationFields.get("stock."+stg);if(e==null)continue;
                    marketObj.put(stg,new JSONObject().put("seed",operationLong(e[0],"시드")).put("max_positions",operationLong(e[1],"최대보유")));
                }
            }else{
                for(String stg:new String[]{"general","ma","trend"}){
                    JSONObject frames=new JSONObject();
                    for(String tf:("trend".equals(stg)
                        ?new String[]{"30m","60m","day"}
                        :new String[]{"5m","30m","60m","day"})){
                        EditText[] e=operationFields.get("coin."+stg+"."+tf);if(e==null)continue;
                        frames.put(tf,new JSONObject().put("seed",operationLong(e[0],"시드")).put("max_positions",operationLong(e[1],"최대보유")));
                    }
                    marketObj.put(stg,new JSONObject().put("frames",frames));
                }
                // 1.2.5 (#250): the virtual-short wallets (own file, validated before anything is committed)
                for(String stg:new String[]{"sref","sma"}){
                    java.util.LinkedHashMap<String,Long> seeds=new java.util.LinkedHashMap<>();
                    for(String tf:ShortControl.FRAMES){
                        EditText[] e=operationFields.get("coin."+stg+"."+tf);if(e==null)continue;
                        seeds.put(tf,operationLong(e[0],"시드"));
                    }
                    if(!seeds.isEmpty())ShortControl.setSeeds(this,ShortControl.kindOf(stg),seeds);
                }
            }
            if(!getSharedPreferences("unified_operation_v076",MODE_PRIVATE).edit()
                .putString("settings",all.toString()).commit())
                throw new IllegalStateException("운용설정 로컬 저장 실패");
            Intent i=new Intent(this,UnifiedTradingService.class);i.setAction(UnifiedTradingService.APPLY_OPERATION);i.putExtra("settings",all.toString());
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
            // Clear only the market whose validated settings were explicitly saved.
            clearSavedOperationDrafts(market);
            main.postDelayed(()->refresh(false),1200);
        }catch(Exception e){
            new AlertDialog.Builder(this).setTitle("운용 설정 확인").setMessage(String.valueOf(e.getMessage())).setPositiveButton("확인",null).show();
        }
    }

    private void renderOperation(){
        operationFields.clear();
        TextView h=text(("stock".equals(market)?"주식":"코인")+" 통합 운용",24);h.setTypeface(null,Typeface.BOLD);content.addView(h);

        JSONObject settings=operationSettings();

        if("stock".equals(market)){
            addFrameOperationSection("MA", "stock","ma",settings);
            addFrameOperationSection("마켓트렌드", "stock","trend",settings);

            TextView single=text("단일 전략 계좌",19);single.setTypeface(null,Typeface.BOLD);single.setTextColor(Color.rgb(224,226,236));single.setPadding(0,dp(18),0,dp(8));content.addView(single);
            LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);
            row.addView(operationSingleCard("stock","close","종가베팅",settings),new LinearLayout.LayoutParams(0,dp(138),1));
            LinearLayout.LayoutParams gp=new LinearLayout.LayoutParams(0,dp(138),1);gp.setMargins(dp(8),0,0,0);row.addView(operationSingleCard("stock","gmo","수급매매",settings),gp);
            content.addView(row,new LinearLayout.LayoutParams(-1,dp(138)));
        }else{
            addFrameOperationSection("MA", "coin","ma",settings);
            addFrameOperationSection("마켓트렌드", "coin","trend",settings);
            addShortOperationSection("기준봉(S) · Bybit 가상 숏","sref");
            addShortOperationSection("MA(S) · Bybit 가상 숏","sma");
        }

        Button save=button("현재 "+("stock".equals(market)?"주식":"코인")+" 전체 계좌 설정 저장",true,this::saveOperationAll);
        save.setTextSize(14);LinearLayout.LayoutParams sv=new LinearLayout.LayoutParams(-1,dp(48));sv.setMargins(0,dp(14),0,0);content.addView(save,sv);

        try{
            JSONObject r=new JSONObject(getSharedPreferences("artitrade_operation_result",MODE_PRIVATE).getString("result","{}"));
            if(r.length()>0){
                TextView st=text(r.optBoolean("ok",false)?"엔진 계좌설정 적용 완료":"일부 계좌설정 적용 실패 · 오류 이력 확인",12);
                st.setTextColor(r.optBoolean("ok",false)?Color.rgb(79,219,170):Color.rgb(255,119,142));st.setPadding(0,dp(7),0,0);content.addView(st);
            }
        }catch(Exception ignored){}

        LinearLayout ctrl=card();TextView t=text("실거래(가상계좌) · PAPER(미매수)",17);t.setTypeface(null,Typeface.BOLD);ctrl.addView(t);
        LinearLayout dr=new LinearLayout(this);dr.setOrientation(LinearLayout.HORIZONTAL);dr.setPadding(0,dp(9),0,0);
        dr.addView(button("PHONE MAIN",false,()->setDesired("phone")),new LinearLayout.LayoutParams(0,dp(44),1));
        LinearLayout.LayoutParams offp=new LinearLayout.LayoutParams(0,dp(44),1);offp.setMargins(dp(8),0,0,0);
        dr.addView(button("자동매매 정지",false,()->setDesired("off")),offp);ctrl.addView(dr);
        LinearLayout.LayoutParams cp=new LinearLayout.LayoutParams(-1,-2);cp.setMargins(0,dp(12),0,0);content.addView(ctrl,cp);
    }

    private void showMserverBackupRecord(String selected){
        String market="주식".equals(selected)?"stock":"coin";
        new Thread(()->{
            try{
                JSONObject latest=DailyRecoveryV003.latest(this,market);
                if(!latest.optBoolean("exists",false)){
                    main.post(()->new AlertDialog.Builder(this)
                        .setTitle("MSERVER 원장 백업")
                        .setMessage("검증 완료된 저장본이 없음. 거래 원장은 변경하지 않았습니다.")
                        .setPositiveButton("확인",null).show());
                    return;
                }
                String date=latest.optString("date");
                String hash=latest.optString("sha256");
                long bytes=latest.optLong("bytes");
                main.post(()->new AlertDialog.Builder(this)
                    .setTitle("MSERVER 최신 원장 · "+selected)
                    .setMessage("저장일 "+date+"\n크기 "+bytes+"바이트\nSHA256 "+
                        (hash.length()>=16?hash.substring(0,16):hash)+
                        "…\n복구 시점은 이 백업 생성 시각까지입니다.")
                    .setNegativeButton("닫기",null)
                    .setPositiveButton("백업 무결성 검증",(dlg,w)->
                        verifyLatestDailyBackupInQuarantine(market))
                    .show());
            }catch(Throwable error){
                main.post(()->new AlertDialog.Builder(this)
                    .setTitle("MSERVER 백업 조회 실패")
                    .setMessage("MSERVER 업데이트·연결 또는 저장본을 확인하십시오. "+
                        error.getClass().getSimpleName())
                    .setPositiveButton("확인",null).show());
            }
        },"artitrade-check-mserver-backup-"+market).start();
    }

    private void verifyLatestDailyBackupInQuarantine(String market){
        new Thread(()->{
            try{
                JSONObject result=DailyRecoveryV003.downloadAndVerify(this,market);
                String report="저장일 "+result.optString("date")+
                    "\n검증 파일 "+result.optInt("files")+
                    "개\nZIP SHA256 검증 완료"+
                    "\n현재 원장은 변경하지 않았습니다.";
                main.post(()->new AlertDialog.Builder(this)
                    .setTitle("복구본 다운로드 · 검증 완료")
                    .setMessage(report).setPositiveButton("확인",null).show());
            }catch(Throwable ex){
                main.post(()->new AlertDialog.Builder(this)
                    .setTitle("복구본 검증 실패 · 원장 유지")
                    .setMessage(ex.getClass().getSimpleName()+": "+
                        String.valueOf(ex.getMessage()))
                    .setPositiveButton("확인",null).show());
            }
        },"artitrade-readonly-backup-recovery").start();
    }

    private void renderMore(){
        TextView h=text("도구",18);h.setTypeface(null,Typeface.BOLD);h.setPadding(0,0,0,dp(8));content.addView(h);
        LinearLayout c=card();c.addView(text("키움 · 업비트 API",13));Button api=button("직접 API 키 설정",true,this::apiSettings);LinearLayout.LayoutParams ap=new LinearLayout.LayoutParams(-1,dp(42));ap.setMargins(0,dp(8),0,0);c.addView(api,ap);content.addView(c);
        LinearLayout p=card();p.addView(text("MSERVER(모바일 서버) · 토큰 등록 후 연결을 검사할 수 있음",13));Button pair=button("토큰 등록 · 연결 확인",true,this::pair);LinearLayout.LayoutParams pp=new LinearLayout.LayoutParams(-1,dp(42));pp.setMargins(0,dp(8),0,0);p.addView(pair,pp);LinearLayout.LayoutParams pc=new LinearLayout.LayoutParams(-1,-2);pc.setMargins(0,dp(8),0,0);content.addView(p,pc);
        LinearLayout daily=card();
        daily.addView(text("MSERVER 원장 백업",15));
        android.content.SharedPreferences dailyStatus=getSharedPreferences(
            "artitrade_daily_backup_v003",MODE_PRIVATE);
        for(String[] item:new String[][]{{"stock","주식 · 20:10"},{"coin","코인 · 11:30"}}){
            String key=item[0],last=dailyStatus.getString("done_date_"+key,"");
            String state=dailyStatus.getString("stage_"+key,"");
            String display=item[1]+"  "+(last.isEmpty()?"저장본 미확인":last)+
                (state.isEmpty()?"":" · "+state);
            TextView stateLabel=text(display,12);
            stateLabel.setPadding(0,dp(5),0,0);
            daily.addView(stateLabel);
        }
        Button checkDaily=button("최근 저장본 확인·검증",true,()->{
            new AlertDialog.Builder(this).setTitle("MSERVER 저장본")
                .setItems(new String[]{"주식","코인"},(dialog,w)->
                    showMserverBackupRecord(w==0?"주식":"코인"))
                .setNegativeButton("취소",null).show();
        });
        LinearLayout.LayoutParams checkLp=new LinearLayout.LayoutParams(-1,dp(42));
        checkLp.setMargins(0,dp(9),0,0);
        daily.addView(checkDaily,checkLp);
        content.addView(daily);

        LinearLayout b=card();
        b.addView(text("화면 꺼짐 · 자동매매 서비스 상태",15));
        android.content.SharedPreferences health=getSharedPreferences(
            "artitrade_background_health_v1",MODE_PRIVATE);
        long last=health.getLong("last_heartbeat_ms",0L);
        boolean serviceOn=health.getBoolean("service_running",false);
        boolean cpu=health.getBoolean("cpu_lock",false);
        boolean wifi=health.getBoolean("wifi_lock",false);
        long elapsed=last>0?Math.max(0,System.currentTimeMillis()-last):-1;
        String runtime=(serviceOn&&elapsed>=0&&elapsed<20000L)
            ?"서비스 작동 · "+(elapsed/1000L)+"초 전 확인":"서비스 중단 또는 응답 지연";
        TextView status=text(runtime,14);
        status.setTextColor(serviceOn&&elapsed<20000L?
            Color.rgb(103,224,184):Color.rgb(255,180,125));
        status.setPadding(0,dp(6),0,dp(2));
        b.addView(status);
        TextView locks=text("CPU 유지 "+(cpu?"적용":"확인 필요")+
            "   /   Wi-Fi 유지 "+(wifi?"적용":"확인 필요"),13);
        locks.setTextColor(Color.rgb(166,190,215));
        b.addView(locks);
        TextView caveat=text("절전 제한·강제 종료·통신 장애 시 주문 중단 가능 · 연결 이상이면 안전 차단",12);
        caveat.setTextColor(PremiumUi.MUTED);
        caveat.setPadding(0,dp(4),0,dp(3));
        b.addView(caveat);
        Button bat=button("절전 예외 설정 열기",false,()->{
            try{startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));}
            catch(Exception ignored){}
        });
        LinearLayout.LayoutParams bp=new LinearLayout.LayoutParams(-1,dp(42));
        bp.setMargins(0,dp(8),0,0);
        b.addView(bat,bp);
        LinearLayout.LayoutParams bc=new LinearLayout.LayoutParams(-1,-2);
        bc.setMargins(0,dp(8),0,0);
        content.addView(b,bc);
    }

    private void empty(String s){TextView e=text(s,13);e.setGravity(Gravity.CENTER);e.setTextColor(PremiumUi.MUTED);e.setPadding(0,dp(22),0,dp(22));content.addView(e);}

    private String strategyName(String m,String s){
        if("trend".equals(s))return "마켓트렌드";
        if("swap".equals(s))return "스와핑";
        if("panic".equals(s))return "마켓패닉";
        if("sref".equals(s))return "기준봉(S)";
        if("sma".equals(s))return "MA(S)";
        if("coin".equals(m))return "ma".equals(s)?"MA":"기준봉";
        if("ma".equals(s))return "MA";if("close".equals(s))return "종가베팅";if("gmo".equals(s))return "수급매매";return "기준봉";
    }

    private String refLabel(String forStrategy){
        return "gmo".equals(forStrategy)?"사건일":
            "close".equals(forStrategy)?"매수시각":"기준시각";
    }

    private String tradeSideOf(JSONObject row){
        String raw=row.optString("side",row.optString("type",row.optString("action","")));
        return TradeExplanation.side(raw);
    }
    /** Keep event/reference time separate from the actual broker/PAPER fill. */
    /** The event key denotes a scheduled candle END, never future market data. */
    private boolean rsiCandleEndIsFuture(Object rawValue){
        if(rawValue==null||rawValue==JSONObject.NULL)return false;
        String raw=String.valueOf(rawValue).trim();
        try{return OffsetDateTime.parse(raw).toInstant().isAfter(Instant.now());}
        catch(java.time.format.DateTimeParseException ignored){}
        try{
            java.time.LocalDateTime end=java.time.LocalDateTime.parse(raw);
            return end.atZone(ZoneId.of("Asia/Seoul")).toInstant().isAfter(Instant.now());
        }catch(java.time.format.DateTimeParseException ignored){}
        try{
            if(raw.matches("[0-9]{14}")){
                java.time.LocalDateTime end=java.time.LocalDateTime.parse(raw,
                    DateTimeFormatter.ofPattern("yyyyMMddHHmmss"));
                return end.atZone(ZoneId.of("Asia/Seoul")).toInstant().isAfter(Instant.now());
            }
            if(raw.matches("[0-9]{8}")){
                java.time.LocalDate day=java.time.LocalDate.parse(raw,
                    DateTimeFormatter.BASIC_ISO_DATE);
                return day.atStartOfDay(ZoneId.of("Asia/Seoul")).toInstant()
                    .isAfter(Instant.now());
            }
        }catch(java.time.format.DateTimeParseException ignored){}
        return false;
    }

    private String referenceTimelineOf(JSONObject row,String originStrategy){
        if("gmo".equals(originStrategy)){
            Object day=firstValue(row,"gmo_d_day","gmo_event_date",
                "event_date","event_day");
            return "수급 D일  "+(day==null?"미기록":researchMoment(day));
        }
        if("close".equals(originStrategy)){
            Object day=firstValue(row,"close_buy_date","entry_date",
                "source_buy_at","buy_at","entry_at","entry_ts");
            return "종가 매수일  "+(day==null?"미기록":researchMoment(day));
        }
        if("trend".equals(originStrategy)){
            Object bar=firstValue(row,"bar_key","signal_bar_end");
            if(bar==null)return "RSI 판정 대상봉  미기록";
            // bar_key is the scheduled candle END, not future market evidence.
            String end=researchMoment(bar);
            if(rsiCandleEndIsFuture(bar)){
                Object observed=firstValue(row,"observed_at","signal_at",
                    "decision_at","entry_at","buy_at","created_at","ts","at");
                return "RSI 실시간 관측  "+(observed==null?"시각 미기록":researchMoment(observed))
                    +"  ·  판정 대상봉 마감예정  "+end;
            }
            return "RSI 판정 대상봉 마감  "+end;
        }
        String maKind=row.optString("ma_v061_kind","");
        if("TURNPOINT".equals(maKind)||"DOWN_BEAR".equals(maKind)){
            Object pivot=firstValue(row,"ma_v061_turnpoint_at",
                "reference_candle_at","ref_ts","ref_at","reference_ts");
            return ("TURNPOINT".equals(maKind)?"MA 전환점 발생  ":
                "MA 하락 음봉 발생  ")+
                (pivot==null?"미기록":researchMoment(pivot));
        }
        Object ref=firstValue(row,"reference_candle_at","ref_ts","ref_at",
            "reference_ts","reference_at","base_candle_time","selected_ref_at");
        return "기준봉 발생  "+(ref==null?"미기록":researchMoment(ref));
    }

    private String evidencePercent3(JSONObject source,String key){
        if(source==null||!source.has(key)||source.isNull(key))return "미기록";
        Object raw=source.opt(key);
        try{
            double value=Double.parseDouble(String.valueOf(raw));
            return finite(value)?String.format(Locale.KOREA,"%.3f%%",value):"미기록";
        }catch(NumberFormatException error){return "미기록";}
    }

    /** The execution fill timestamp must outrank reference-candle/event dates. */
    private String fillTimeOf(JSONObject row,String kind,String originStrategy){
        String[] keys="executions".equals(kind)?
            new String[]{"filled_at","executed_at","fill_at","fill_time","executed_time",
                "trade_time","trade_at","time","ts","at","sold_at","sell_at",
                "buy_at","entry_at","created_at"}:
            "positions".equals(kind)?
                new String[]{"buy_filled_at","entry_filled_at","filled_at","buy_at","entry_at",
                    "entry_ts","buy_ts","time","ts","created_at"}:
                new String[]{"submitted_at","ordered_at","order_at","created_at","since_ts",
                    "buy_at","at","ts"};
        for(String key:keys){
            Object v=row.opt(key);
            if(v==null||v==JSONObject.NULL||String.valueOf(v).trim().isEmpty())continue;
            boolean explicitlyUtc=key.toLowerCase(Locale.ROOT).contains("utc")||
                "UTC".equalsIgnoreCase(row.optString("timestamp_timezone",""))||
                "UTC".equalsIgnoreCase(row.optString("time_zone",""));
            String formatted=TradeExplanation.kst(v,explicitlyUtc);
            if(!formatted.startsWith("시각 형식")&&!formatted.startsWith("체결시각 미기록"))
                return formatted;
        }
        return "체결시각 미기록";
    }
    /** A sell must show its SELL decision, not the first BUY reason on the position. */
    private String tradeReasonOf(JSONObject row,String action){
        final String[] keys;
        if("매도".equals(action)){
            keys=new String[]{"sell_reason","exit_reason","sell_cause","exit_cause",
                "fill_reason","execution_reason","order_reason","reason",
                "purpose","exit_signal","decision","cause"};
        }else if("매수".equals(action)){
            keys=new String[]{"buy_reason","entry_reason","buy_cause","entry_cause",
                "fill_reason","execution_reason","order_reason","reason",
                "purpose","signal_reason","decision","cause"};
        }else{
            keys=new String[]{"reason","decision","cause","signal_reason","purpose"};
        }
        for(String key:keys){
            Object val=row.opt(key);
            if(val==null||val==JSONObject.NULL)continue;
            String raw=String.valueOf(val).trim();
            if(raw.isEmpty()||"null".equalsIgnoreCase(raw))continue;
            String normalized=trendWord(row,TradeExplanation.shortReason(raw,action));
            // A bare BUY signal cannot explain a later SELL execution.
            if("매도".equals(action)&&normalized.contains("매수 기준 충족"))
                continue;
            return normalized;
        }
        return TradeExplanation.shortReason("",action);
    }

    private String timeOf(JSONObject row,String forStrategy){
        String[] keys="gmo".equals(forStrategy)
            ?new String[]{"event_date","gmo_event_date","event_day","at","ts"}
            :"close".equals(forStrategy)
                ?new String[]{"buy_at","entry_at","entry_ts","buy_ts","first_buy_at","at","ts"}
                :new String[]{"ref_ts","ref_at","reference_ts","reference_at",
                    "base_candle_time","bar_at","selected_ref_at","signal_at",
                    "entry_at","buy_at","created_at","at","ts"};
        for(String key:keys){
            Object v=row.opt(key);
            if(v!=null&&v!=JSONObject.NULL&&!String.valueOf(v).isEmpty()){
                String formatted=formatKst(v);
                if(!"미기록".equals(formatted))return formatted;
            }
        }
        return "미기록";
    }

    private String refLabel(){return refLabel(strategy);}

    /** Four rapid taps on a symbol name; never triggers any trading action. */
    private void bindSymbolFourTap(TextView name,JSONObject row,String rowMarket){
        name.setOnClickListener(v->{
            String key=rowMarket+":"+row.optString("code",row.optString("market","")).trim();
            long now=android.os.SystemClock.uptimeMillis();
            if(key.equals(lastTappedSymbol)&&now-lastSymbolTapMs<=850L)
                consecutiveSymbolTaps++;
            else consecutiveSymbolTaps=1;
            lastTappedSymbol=key;lastSymbolTapMs=now;
            if(consecutiveSymbolTaps==4){
                consecutiveSymbolTaps=0;
                openSymbolInBrowser(row,rowMarket);
            }
        });
        PremiumUi.tapMotion(name);
    }

    private void openSymbolInBrowser(JSONObject row,String rowMarket){
        String raw=row.optString("code",row.optString("market","")).trim().toUpperCase(Locale.ROOT);
        final String url;
        if("stock".equals(rowMarket)){
            // Only Korean six-digit stock codes may be opened at Naver Finance.
            if(!raw.matches("[0-9]{6}"))return;
            url="https://finance.naver.com/item/main.naver?code="+raw;
        }else{
            String pair=raw;
            if(pair.startsWith("CRIX.UPBIT."))pair=pair.substring("CRIX.UPBIT.".length());
            if(!pair.matches("(KRW|BTC|USDT)-[A-Z0-9]{2,20}"))return;
            url="https://upbit.com/exchange?code=CRIX.UPBIT."+pair;
        }
        Intent browser=new Intent(Intent.ACTION_VIEW,Uri.parse(url));
        browser.addCategory(Intent.CATEGORY_BROWSABLE);
        browser.setPackage("com.android.chrome");
        try{startActivity(browser);}
        catch(android.content.ActivityNotFoundException chromeMissing){
            browser.setPackage(null);
            try{startActivity(browser);}catch(Exception e){
                new RuntimeCrashStore(this).add("symbol_browser_open",e);
            }
        }
    }

    /** 0.10.0 (#223): the coin's BTC relation (majority of its accumulated BTC surge / plunge bars), e.g. "  ·  BTC추종 7/9"; empty when there is none. */
    private String btcTag(JSONObject r){
        String text=r==null?"":r.optString("btc_follow","").trim();
        return text.isEmpty()?"":"  ·  "+text;
    }

    private String nameOf(JSONObject r){
        String[] keys={"name","korean_name","symbol","ticker","code","market"};String x="";
        for(String k:keys){x=r.optString(k,"").trim();if(!x.isEmpty())break;}if(x.isEmpty())return "종목 미기록";
        if("coin".equals(market)&&!x.matches(".*[가-힣].*")){String s=x.replace("KRW-","").replace("BTC-","").replace("USDT-","").toUpperCase(Locale.ROOT);return coinName(s);}
        return x;
    }

    private String coinName(String s){
        switch(s){case "BTC":return "비트코인";case "ETH":return "이더리움";case "XRP":return "리플";case "SOL":return "솔라나";case "DOGE":return "도지코인";case "ADA":return "에이다";case "AVAX":return "아발란체";case "DOT":return "폴카닷";case "LINK":return "체인링크";case "TRX":return "트론";case "BCH":return "비트코인캐시";case "ETC":return "이더리움클래식";case "SUI":return "수이";default:return s;}
    }

    private String reasonOf(JSONObject r){return tradeReasonOf(r,"판단");}

    private String timeOf(JSONObject r){return timeOf(r,strategy);}

    private String formatKst(Object v){
        String text=TradeExplanation.kst(v,false);
        return text.startsWith("시각 형식")||text.startsWith("체결시각 미기록")
            ?"미기록":text;
    }

    private String number(double v){if(!finite(v))return "—";NumberFormat f=NumberFormat.getNumberInstance(Locale.KOREA);f.setMaximumFractionDigits(Math.abs(v)>=100?0:2);return f.format(v);}
    private String money(double v){return WonFormat.won(v);}
    private String pct(double v){return finite(v)?number(v)+"%":"—";}
    private void paintProfit(TextView t,double v){if(!finite(v))return;t.setTextColor(v>0?Color.rgb(62,224,181):v<0?Color.rgb(255,119,133):Color.rgb(240,247,255));}

    private void confirmManualTrend(String targetMarket,boolean enable){
        if(!("stock".equals(targetMarket)||"coin".equals(targetMarket)))return;
        String subject="stock".equals(targetMarket)?"주식 MA":"코인 MA";
        String title=enable?"마켓트렌드 수동 ON":"시장점수 자동 모드로 복귀";
        String detail=enable?
            subject+"의 신규매수 방식을 시장점수와 관계없이 RSI(20) 마켓트렌드로 전환합니다. "+
            "시장점수가 양수이거나 수신되지 않아도 조건을 충족하면 실거래 주문이 발생할 수 있습니다.":
            subject+"의 신규매수 방식을 시장점수 자동 전환으로 되돌립니다. "+
            "시장점수가 음수면 마켓트렌드가 계속 적용됩니다.";
        new AlertDialog.Builder(this).setTitle(title)
            .setMessage(detail+"\n\n기존 보유종목의 매도조건은 유지되며, "+
                "브로커 미확정 주문의 취소·체결은 별도 확인이 필요합니다. "+
                "수동 설정은 앱 재시작 후에도 유지됩니다.")
            .setNegativeButton("취소",null)
            .setPositiveButton("전환 요청",(d,w)->{
                try{
                    Intent intent=new Intent(this,UnifiedTradingService.class);
                    intent.setAction(UnifiedTradingService.SET_TREND_MANUAL);
                    intent.putExtra("market",targetMarket);
                    intent.putExtra("enabled",enable);
                    if(Build.VERSION.SDK_INT>=26)startForegroundService(intent);
                    else startService(intent);
                    main.postDelayed(()->refresh(false),2900);
                }catch(Throwable e){
                    new RuntimeCrashStore(this).add("manual_trend_ui",e);
                    new AlertDialog.Builder(this).setTitle("수동 전환 요청 실패")
                        .setMessage(String.valueOf(e.getMessage()))
                        .setPositiveButton("확인",null).show();
                }
            }).show();
    }

    private void setDesired(String desired){
        io.execute(()->{try{new LocalHubClient(this).control(market,desired);}catch(Exception e){new RuntimeCrashStore(this).add("native_desired_"+market,e);}main.post(()->refresh(false));});
    }

    private void setLive(boolean enabled){
        if(!enabled){applyLive(false);return;}
        String name="stock".equals(market)?"주식":"코인";
        new AlertDialog.Builder(this).setTitle(name+" 실거래 자동주문 ON")
            .setMessage("최신 EXE 전략 신호가 실제 계좌 주문으로 전송됩니다. 부분체결·응답불명은 자동 정지합니다.")
            .setNegativeButton("취소",null).setPositiveButton("실거래 ON",(d,w)->applyLive(true)).show();
    }

    private void applyLive(boolean enabled){
        try{Intent i=new Intent(this,UnifiedTradingService.class);i.setAction(UnifiedTradingService.SET_LIVE);i.putExtra("market",market);i.putExtra("enabled",enabled);if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);main.postDelayed(()->refresh(false),1000);}catch(Throwable e){new RuntimeCrashStore(this).add("native_live_"+market,e);}
    }

    private String mserverErrorHelp(String raw){
        String e=(raw==null?"":raw).toLowerCase(Locale.ROOT);
        if(e.contains("unauthorized")||e.contains("401"))return "연결 토큰이 MSERVER의 토큰과 다름";
        if(e.contains("timeout")||e.contains("timed out"))return "암호화 원장 저장 응답시간 초과 (자동 재시도 대상)";
        if(e.contains("data_too_large")||e.contains("too_large")||e.contains("413"))return "원장 자료가 서버 허용 용량을 초과함";
        if(e.contains("server_storage_failed"))return "MSERVER 내부 저장 처리 실패 · 앱 오류이력 확인";
        if(e.contains("connection refused")||e.contains("connectexception"))return "MSERVER가 꺼져 있거나 8765 포트에 연결되지 않음";
        if(e.contains("revision_conflict"))return "원장 기록 버전 충돌 · 최신 버전 재확인 필요";
        if(e.contains("invalid_key"))return "원장 항목 이름이 서버에서 허용되지 않음";
        if(e.isEmpty())return "기존 실패 기록이 사라졌거나 원장 생성 대기 중";
        return "원장 게시 중 예외 발생 · 진단 코드 확인";
    }

    // 0.7.3: stop / resume a strategy (or one time frame) for coin and stock. New entries only; held positions keep their exit rules.
    private void requestStrategyPause(String request){
        try{
            Intent i=new Intent(this,UnifiedTradingService.class);
            i.setAction(UnifiedTradingService.SET_STRATEGY_PAUSE);
            i.putExtra("request",request);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("strategy_pause_ui",e);
        }
    }

    /** 1.4.5 (#275): 즉시매수 of a supply-demand buy-wait row. The service handles it on its own thread at once (paper buy only); the answer is shown in plain words. */
    private void requestGmoImmediateBuy(final String code,final String name){
        if(code==null||code.isEmpty())return;
        final long sentAt=System.currentTimeMillis();
        final AlertDialog box=new AlertDialog.Builder(this).setTitle(name+" 즉시매수")
            .setMessage("현재가와 조건가를 확인하는 중입니다…").setPositiveButton("닫기",null).create();
        box.show();
        try{
            Intent i=new Intent(this,UnifiedTradingService.class);
            i.setAction(UnifiedTradingService.GMO_IMMEDIATE_BUY);
            i.putExtra("request",new JSONObject().put("code",code).toString());
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("gmo_immediate_buy_ui",e);
            box.setMessage("요청을 보내지 못했습니다. 다시 눌러 주세요");
            return;
        }
        pollGmoImmediateBuy(code,sentAt,box,0);
    }

    private void pollGmoImmediateBuy(final String code,final long sentAt,final AlertDialog box,final int tries){
        main.postDelayed(()->{
            try{
                android.content.SharedPreferences p=getSharedPreferences("artitrade_gmo_immediate_buy_v145",MODE_PRIVATE);
                if(p.getLong("at",0L)>=sentAt&&code.equals(p.getString("code",""))){
                    JSONObject r=new JSONObject(p.getString("result","{}"));
                    boolean ok=r.optBoolean("ok",false);
                    box.setTitle(ok?"즉시매수 완료":"즉시매수 못 함");
                    box.setMessage(r.optString("message","결과를 읽지 못했습니다"));
                    if(ok)refresh(false);
                    return;
                }
            }catch(Throwable ignored){}
            if(tries>=40){box.setMessage("응답이 늦습니다. 잠시 뒤 매수대기·보유종목에서 확인해 주세요");return;}
            pollGmoImmediateBuy(code,sentAt,box,tries+1);
        },500L);
    }

    private void openStrategyPauseDialog(){
        requestStrategyPause("{\"op\":\"get\"}");
        main.postDelayed(()->showStrategyPauseDialog(null),1100);
    }

    private final java.util.Map<String,CheckBox> pauseBoxes=new java.util.HashMap<>();
    private boolean pauseSyncing=false;
    private AlertDialog pauseDialog;

    private static String pauseKey(String market,String sid,String frame){return market+"|"+sid+"|"+(frame==null?"*":frame);}

    private void sendStrategyPause(String market,String strategyId,String frame,boolean paused,AlertDialog current){
        try{
            JSONObject req=new JSONObject().put("op","set").put("market",market).put("strategy",strategyId)
                .put("frame",frame==null?"*":frame).put("paused",paused);
            requestStrategyPause(req.toString());
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("strategy_pause_ui_set",e);
        }
        // 1.2.5: the dialog stays open and keeps its scroll position; only the check marks are brought in line with the engine's answer
        main.postDelayed(()->{syncStrategyPauseDialog();render();},1100);      // 1.4.2: the dashboard follows the switch (stopped time frame hidden / running time frame shown)
    }

    private JSONObject strategyPauseState(){
        try{
            JSONObject r=new JSONObject(getSharedPreferences("artitrade_strategy_pause_v0730",MODE_PRIVATE).getString("result","{}"));
            if(r.optBoolean("ok",false))return r.optJSONObject("state");
        }catch(Throwable ignored){}
        return null;
    }

    /** Sets check marks / enabled state of the open dialog in place (no dismiss, no rebuild, no scroll jump). */
    private void syncStrategyPauseDialog(){
        if(pauseDialog==null||!pauseDialog.isShowing())return;
        JSONObject state=strategyPauseState();
        if(state==null)return;
        pauseSyncing=true;
        try{
            for(String market:new String[]{"coin","stock"}){
                JSONArray rows=state.optJSONObject("markets")==null?null:state.optJSONObject("markets").optJSONArray(market);
                for(int i=0;rows!=null&&i<rows.length();i++){
                    JSONObject row=rows.optJSONObject(i);if(row==null)continue;
                    String sid=row.optString("id");
                    boolean wholePaused=row.optBoolean("paused",false);
                    CheckBox whole=pauseBoxes.get(pauseKey(market,sid,null));
                    if(whole!=null&&whole.isChecked()==wholePaused)whole.setChecked(!wholePaused);
                    JSONArray frames=row.optJSONArray("frames"),stopped=row.optJSONArray("paused_frames");
                    for(int f=0;frames!=null&&f<frames.length();f++){
                        String frame=frames.optString(f);
                        boolean frameStopped=false;
                        for(int k=0;stopped!=null&&k<stopped.length();k++)if(frame.equals(stopped.optString(k)))frameStopped=true;
                        CheckBox box=pauseBoxes.get(pauseKey(market,sid,frame));
                        if(box==null)continue;
                        boolean want=!wholePaused&&!frameStopped;
                        if(box.isChecked()!=want)box.setChecked(want);
                        box.setEnabled(!wholePaused);
                    }
                }
            }
        }finally{pauseSyncing=false;}
    }

    private void showStrategyPauseDialog(AlertDialog previous){
        if(pauseDialog!=null&&pauseDialog.isShowing()){syncStrategyPauseDialog();return;}      // already open: never rebuild it
        JSONObject state=strategyPauseState();
        pauseBoxes.clear();
        AlertDialog.Builder builder=new AlertDialog.Builder(this);
        android.content.Context ctx=builder.getContext();
        ScrollView scroll=new ScrollView(ctx);
        LinearLayout body=new LinearLayout(ctx);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(18),dp(6),dp(18),dp(6));
        scroll.addView(body);
        TextView note=new TextView(ctx);
        note.setText("체크 = 운영 중. 체크를 끄면 그 전략(또는 시간봉)은 새 매수대기·신규매수를 하지 않고, "+
            "이미 매수대기 중인 주문은 취소됩니다. 보유 종목의 매도는 계속 유지됩니다. "+
            "한 시간봉만 끄면 같은 전략의 다른 시간봉은 그 종목을 정상적으로 매수합니다.");
        note.setTextSize(12);
        body.addView(note);
        if(state==null){
            TextView none=new TextView(ctx);
            none.setText("\n업비트·주식 전략 운영 상태를 아직 읽지 못했습니다. 엔진이 시작된 뒤 다시 열어 주세요.");
            none.setTextSize(13);
            body.addView(none);
        }else{
            for(final String market:new String[]{"coin","stock"}){
                JSONArray rows=state.optJSONObject("markets")==null?null:state.optJSONObject("markets").optJSONArray(market);
                if(rows==null)continue;
                TextView head=new TextView(ctx);
                head.setText("\n"+("coin".equals(market)?"코인":"주식"));
                head.setTextSize(15);
                head.setPadding(0,dp(8),0,dp(2));
                body.addView(head);
                for(int i=0;i<rows.length();i++){
                    JSONObject row=rows.optJSONObject(i);
                    if(row==null)continue;
                    final String sid=row.optString("id");
                    boolean wholePaused=row.optBoolean("paused",false);
                    CheckBox whole=new CheckBox(ctx);
                    whole.setText(row.optString("label")+" 전체");
                    whole.setChecked(!wholePaused);
                    whole.setOnCheckedChangeListener((b,checked)->{
                        if(pauseSyncing)return;
                        for(Map.Entry<String,CheckBox> e:pauseBoxes.entrySet())
                            if(e.getKey().startsWith(market+"|"+sid+"|")&&!e.getKey().endsWith("|*"))e.getValue().setEnabled(checked);
                        sendStrategyPause(market,sid,null,!checked,pauseDialog);
                    });
                    pauseBoxes.put(pauseKey(market,sid,null),whole);
                    body.addView(whole);
                    JSONArray frames=row.optJSONArray("frames");
                    JSONArray stopped=row.optJSONArray("paused_frames");
                    if(frames==null)continue;
                    for(int f=0;f<frames.length();f++){
                        final String frame=frames.optString(f);
                        boolean frameStopped=false;
                        for(int k=0;stopped!=null&&k<stopped.length();k++)
                            if(frame.equals(stopped.optString(k)))frameStopped=true;
                        CheckBox box=new CheckBox(ctx);
                        box.setText("   · "+("day".equals(frame)?"일봉":frame.replace("m","분봉")));
                        box.setChecked(!wholePaused&&!frameStopped);
                        box.setEnabled(!wholePaused);
                        box.setOnCheckedChangeListener((b,checked)->{
                            if(pauseSyncing)return;
                            sendStrategyPause(market,sid,frame,!checked,pauseDialog);
                        });
                        pauseBoxes.put(pauseKey(market,sid,frame),box);
                        body.addView(box);
                    }
                }
            }
        }
        // 1.2.5 (#250): the virtual-short strategies (own switch file, applied by the short loop at its next cycle; held virtual positions keep their exits)
        TextView shortHead=new TextView(ctx);
        shortHead.setText("\n코인 숏 · Bybit 가상");
        shortHead.setTextSize(15);
        shortHead.setPadding(0,dp(8),0,dp(2));
        body.addView(shortHead);
        final JSONObject control=ShortControl.read(this);
        for(final String kind:ShortControl.KINDS){
            final CheckBox whole=new CheckBox(ctx);
            whole.setText(ShortControl.label(kind)+" 전체");
            whole.setChecked(!ShortControl.paused(control,kind));
            final java.util.ArrayList<CheckBox> frameBoxes=new java.util.ArrayList<>();
            whole.setOnCheckedChangeListener((b,checked)->{
                if(pauseSyncing)return;
                try{ShortControl.setPaused(this,kind,null,!checked);}catch(Throwable e){new RuntimeCrashStore(this).add("short_pause_ui",e);}
                for(CheckBox fb:frameBoxes)fb.setEnabled(checked);
            });
            body.addView(whole);
            for(final String frame:ShortControl.FRAMES){
                CheckBox box=new CheckBox(ctx);
                box.setText("   · "+("day".equals(frame)?"일봉":frame.replace("m","분봉")));
                box.setChecked(!ShortControl.paused(control,kind)&&!ShortControl.framePaused(control,kind,frame));
                box.setEnabled(!ShortControl.paused(control,kind));
                box.setOnCheckedChangeListener((b,checked)->{
                    if(pauseSyncing)return;
                    try{ShortControl.setPaused(this,kind,frame,!checked);}catch(Throwable e){new RuntimeCrashStore(this).add("short_pause_ui",e);}
                });
                frameBoxes.add(box);
                body.addView(box);
            }
        }
        builder.setTitle("전략 운영 (중단/실행)").setView(scroll).setPositiveButton("닫기",null);
        pauseDialog=builder.create();
        pauseDialog.setOnDismissListener(d->{pauseDialog=null;pauseBoxes.clear();});
        pauseDialog.show();
    }

    private void togglePcLiveSync(){
        boolean current=getSharedPreferences("artitrade_pc_live_sync_v1",
            MODE_PRIVATE).getBoolean("enabled",false);
        boolean enable=!current;
        try{
            Intent i=new Intent(this,UnifiedTradingService.class);
            i.setAction(UnifiedTradingService.SET_PC_SYNC);
            i.putExtra("enabled",enable);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);
            new AlertDialog.Builder(this)
                .setTitle(enable?"PC와 실시간연동 시작":"PC와 실시간연동 중지")
                .setMessage(enable?
                    "현재 휴대폰 원장을 MSERVER로 전송하고, 이후 변경된 원장만 갱신합니다. "+
                    "PC에서는 읽기 전용 실시간 수신기를 실행해야 합니다. 매매·주문 설정에는 영향이 없습니다.":
                    "MSERVER 자동 전송을 중지합니다. 휴대폰 내부 원장 저장과 매매 기능은 계속 유지됩니다.")
                .setPositiveButton("확인",null).show();
            main.postDelayed(()->{
                refresh(false);
                if(drawerOverlay!=null){closeSettingsDrawer();main.postDelayed(this::openSettingsDrawer,220);}
            },650);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("pc_live_sync_toggle",e);
        }
    }

    private void requestLedgerRepublish(){
        try{
            Intent intent=new Intent(this,UnifiedTradingService.class);
            intent.setAction(UnifiedTradingService.RETRY_SYNC);
            if(Build.VERSION.SDK_INT>=26)startForegroundService(intent);else startService(intent);
            new AlertDialog.Builder(this).setTitle("원장 게시 재시도")
                .setMessage("연결 및 인증을 다시 확인한 뒤 기존 주식·코인 원장을 순서대로 게시합니다.\n실거래 ON/OFF 설정과 주문에는 영향을 주지 않습니다.")
                .setPositiveButton("확인",null).show();
            main.postDelayed(()->refresh(false),2300);
        }catch(Throwable e){
            new RuntimeCrashStore(this).add("mserver_retry_ui",e);
            new AlertDialog.Builder(this).setTitle("MSERVER 재시도 실패")
                .setMessage(String.valueOf(e.getMessage())).setPositiveButton("확인",null).show();
        }
    }

    private void pair(){
        EditText input=new EditText(this);
        input.setSingleLine(true);
        input.setTextSize(14);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        input.setHint("MSERVER 64자리 연결 토큰");
        new AlertDialog.Builder(this)
            .setTitle("MSERVER(모바일 서버) 연결")
            .setMessage("MSERVER 앱의 '연결 토큰 보기'에 표시된 64자리 값을 입력하십시오. 저장 직후 실제 인증까지 확인합니다.")
            .setView(input).setNegativeButton("취소",null)
            .setPositiveButton("저장 및 인증",(d,w)->{
                String raw=input.getText().toString().trim();
                try{
                    LocalHubClient client=new LocalHubClient(this);
                    client.storePairingToken(raw);
                    io.execute(()->{
                        try{
                            JSONObject status=client.status();
                            boolean ok=status.optBoolean("ok",false);
                            String error=status.optString("error","");
                            int http=status.optInt("http_status",200);
                            main.post(()->{
                                refresh(false);
                                if(ok){
                                    // Pairing does not imply consent to continuous or one-shot transfer.
                                    new AlertDialog.Builder(this).setTitle("MSERVER 인증 정상")
                                        .setMessage("토큰 저장 및 인증이 완료되었습니다.\n이 값은 기기 로컬 보안저장소에 유지됩니다.")
                                        .setPositiveButton("확인",null).show();
                                }else{
                                    String msg=("unauthorized".equals(error)||http==401)
                                        ?"토큰 불일치입니다. 현재 실행 중인 MSERVER의 새 64자리 토큰을 다시 확인하십시오."
                                        :"MSERVER 응답 오류: "+(error.isEmpty()?"HTTP "+http:error);
                                    new AlertDialog.Builder(this).setTitle("MSERVER 인증 실패")
                                        .setMessage(msg).setPositiveButton("확인",null).show();
                                }
                            });
                        }catch(Exception e){
                            main.post(()->new AlertDialog.Builder(this).setTitle("MSERVER 연결 실패")
                                .setMessage("MSERVER가 실행 중인지 확인하십시오.\n"+e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()))
                                .setPositiveButton("확인",null).show());
                        }
                    });
                }catch(Exception e){
                    new AlertDialog.Builder(this).setTitle("토큰 형식 확인")
                        .setMessage("64자리 16진수 연결 토큰을 확인하십시오.")
                        .setPositiveButton("확인",null).show();
                }
            }).show();
    }

    private void apiSettings(){
        BrokerSecretStore store=new BrokerSecretStore(this);JSONObject saved=store.status();
        boolean stockMarket="stock".equals(market);
        LinearLayout form=new LinearLayout(this);form.setOrientation(LinearLayout.VERTICAL);form.setPadding(dp(12),dp(6),dp(12),dp(6));
        EditText first=new EditText(this),second=new EditText(this);
        if(stockMarket){
            first.setHint(saved.optBoolean("kiwoom_saved",false)?"App Key · "+saved.optString("kiwoom_key_masked","저장됨"):"키움 App Key");
            second.setHint(saved.optBoolean("kiwoom_saved",false)?"App Secret · 저장됨":"키움 App Secret");
        }else{
            first.setHint(saved.optBoolean("upbit_saved",false)?"Access Key · "+saved.optString("upbit_access_masked","저장됨"):"업비트 Access Key");
            second.setHint(saved.optBoolean("upbit_saved",false)?"Secret Key · 저장됨":"업비트 Secret Key");
        }
        for(EditText v:new EditText[]{first,second}){
            v.setSingleLine(true);v.setTextSize(14);v.setTextColor(Color.WHITE);v.setHintTextColor(Color.rgb(130,140,163));
            v.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
            form.addView(v,new LinearLayout.LayoutParams(-1,dp(54)));
        }
        String name=stockMarket?"키움":"업비트";
        new AlertDialog.Builder(this).setTitle(name+" 직접 API 설정")
            .setMessage("빈 칸은 기존 값을 유지합니다. 저장 직후 실제 인증 요청으로 검증합니다.")
            .setView(form).setNegativeButton("취소",null)
            .setNeutralButton(name+" 키 삭제",(d,w)->{
                if(stockMarket)store.saveKiwoom("","");else store.saveUpbit("","");
                getSharedPreferences("broker_probe_v1",MODE_PRIVATE).edit().clear().apply();restartFeeds();refresh(false);
            })
            .setPositiveButton("저장",(d,w)->{
                String x=first.getText().toString().trim(),y=second.getText().toString().trim();
                if(x.isEmpty()!=y.isEmpty()){
                    new AlertDialog.Builder(this).setTitle(name+" 키 확인").setMessage("두 키를 모두 입력하거나 둘 다 비워 기존 값을 유지하십시오.").setPositiveButton("확인",null).show();return;
                }
                if(!x.isEmpty()){
                    if(stockMarket)store.saveKiwoom(x,y);else store.saveUpbit(x,y);
                }
                runBrokerProbe(true);
            }).show();
    }

    private void autoProbeBroker(){
        if(brokerProbeIssued)return;
        BrokerSecretStore store=new BrokerSecretStore(this);
        if(!store.hasKiwoom()&&!store.hasUpbit())return;
        long last=getSharedPreferences("broker_probe_v1",MODE_PRIVATE).getLong("checked_at",0L);
        if(System.currentTimeMillis()-last<6L*60L*60L*1000L)return;
        brokerProbeIssued=true;
        io.execute(()->{
            JSONObject result=BrokerApiProbe.all(store);
            getSharedPreferences("broker_probe_v1",MODE_PRIVATE).edit().putString("result",result.toString()).putLong("checked_at",System.currentTimeMillis()).apply();
            main.post(()->refresh(false));
        });
    }

    private void runBrokerProbe(boolean restartAfter){
        final String selected=market;
        io.execute(()->{
            BrokerSecretStore store=new BrokerSecretStore(this);
            JSONObject prior;
            try{prior=new JSONObject(getSharedPreferences("broker_probe_v1",MODE_PRIVATE).getString("result","{}"));}catch(Exception e){prior=new JSONObject();}
            JSONObject one="stock".equals(selected)?BrokerApiProbe.kiwoom(store):BrokerApiProbe.upbit(store);
            try{prior.put("stock".equals(selected)?"kiwoom":"upbit",one).put("checked_at",System.currentTimeMillis());}catch(Exception ignored){}
            final JSONObject result=prior;
            getSharedPreferences("broker_probe_v1",MODE_PRIVATE).edit().putString("result",result.toString()).putLong("checked_at",System.currentTimeMillis()).apply();
            if(restartAfter)main.post(this::restartFeeds);
            main.post(()->{
                refresh(false);
                String broker="stock".equals(selected)?"키움":"업비트";
                String msg=one.optBoolean("ok",false)?"인증 정상":one.optString("message","인증 실패");
                if(one.optBoolean("ip_hint",false))msg+="\n허용 IP 불일치 응답";
                String code=one.optString("error_name","");
                if(!code.isEmpty())msg+="\n오류코드: "+code;
                new AlertDialog.Builder(this).setTitle(broker+" API 인증 검사").setMessage(msg).setPositiveButton("확인",null).show();
                if(drawerOverlay!=null){closeSettingsDrawer();main.postDelayed(this::openSettingsDrawer,220);}
            });
        });
    }

    private void restartFeeds(){try{Intent i=new Intent(this,UnifiedTradingService.class);i.setAction(UnifiedTradingService.RESTART_FEEDS);if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);}catch(Exception e){new RuntimeCrashStore(this).add("native_restart_feeds",e);}}

    /** Mandatory one-time new PAPER epoch, isolated from all trading threads.
      * Called before the first Activity-created START intent. No broker login,
      * history import, order execution, or APK signing is performed here.
      */
    private void beginMandatoryPaperFreshStart(){
        renderFreshStartBlocked("신규 PAPER 원장 생성 중 · 기존 8전략 보유/체결/연구 자료 폐기");
        new Thread(()->{
            try{
                // An existing service or Python interpreter could still own
                // SQLite WAL / exchange threads. Never delete under its feet.
                if(UnifiedTradingService.isServiceActiveForFreshReset()){
                    stopService(new Intent(this,UnifiedTradingService.class));
                    throw new IllegalStateException(
                        "SERVICE_WAS_ACTIVE_REOPEN_APP_FOR_COLD_RESET");
                }
                if(Python.isStarted()){
                    throw new IllegalStateException(
                        "PYTHON_ALREADY_RUNNING_REOPEN_APP_FOR_COLD_RESET");
                }
                android.content.SharedPreferences live=getSharedPreferences(
                    "unified_live_orders",MODE_PRIVATE);
                if(live.getBoolean("live_stock",false)||
                   live.getBoolean("live_coin",false))
                    throw new SecurityException(
                        "LIVE_BROKER_ENABLED_PAPER_RESET_BLOCKED");
                File ledger=new File(getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
                if(!ledger.isDirectory()&&!ledger.mkdirs())
                    throw new IOException("FRESH_LEDGER_DIRECTORY_CREATE_FAILED");
                Python.start(new AndroidPlatform(getApplicationContext()));
                String raw=Python.getInstance()
                    .getModule("fresh_epoch_reset_v106")
                    .callAttr("reset_once_json",ledger.getAbsolutePath())
                    .toString();
                JSONObject result=new JSONObject(raw);
                String phase=result.optString("status","");
                if(!"COMMITTED".equals(phase)&&
                   !"ALREADY_COMMITTED".equals(phase))
                    throw new IllegalStateException(
                        "FRESH_PAPER_RESET_NOT_COMMITTED:"+phase);
                // In-process caches can no longer refer to 2026-11-14 or
                // any previous PC ZIP. Settings/API secrets are preserved.
                FreshEpochGateV106.clearDerivedCachesIfNeeded(this);
                if(FreshEpochGateV106.mandatoryFreshStartPending(this))
                    throw new IllegalStateException(
                        "FRESH_PAPER_MARKER_NOT_COMMITTED");
                main.post(()->{
                    renderFreshStartBlocked(
                        "새 PAPER 원장 초기화 완료 · 주식·코인 8전략 모두 0건에서 시작");
                    // Re-enter normal onCreate only AFTER durable commit.
                    main.postDelayed(this::recreate,200);
                });
            }catch(Throwable error){
                try{new RuntimeCrashStore(this).add(
                    "mandatory_first_paper_epoch",error);}
                catch(Throwable ignored){}
                String code=error.getClass().getSimpleName()+": "+
                    String.valueOf(error.getMessage());
                main.post(()->renderFreshStartBlocked(
                    "초기화 차단 · "+code+
                    "\n기존 데이터는 자동 복구·승계하지 않습니다."+
                    "\n앱을 완전히 종료한 뒤 다시 실행하십시오."));
            }
        },"artitrade-mandatory-fresh-epoch-no-broker").start();
    }

    private void renderFreshStartBlocked(String message){
        if(root==null){
            root=new FrameLayout(this);
            root.setBackgroundColor(PremiumUi.BG);
            setContentView(root);
        }
        root.removeAllViews();
        LinearLayout panel=new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER);
        panel.setPadding(dp(28),dp(20),dp(28),dp(20));
        TextView headline=text("ARTITRADE · 신규 PAPER 원장",21);
        headline.setGravity(Gravity.CENTER);
        panel.addView(headline);
        TextView details=text(message,13);
        details.setTextColor(PremiumUi.MUTED);
        details.setPadding(0,dp(16),0,dp(18));
        details.setGravity(Gravity.CENTER);
        panel.addView(details);
        // Never offer an option to bypass the first reset and use old data.
        root.addView(panel,new FrameLayout.LayoutParams(-1,-1));
    }

    private void startRuntimeLater(){
        if(runtimeStartIssued)return;runtimeStartIssued=true;
        main.postDelayed(()->{try{Intent i=new Intent(this,UnifiedTradingService.class);i.setAction(UnifiedTradingService.START);if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);}catch(Throwable e){new RuntimeCrashStore(this).add("native_runtime_start",e);}},140);
    }

    private void showFatal(Throwable e){
        if(root==null){root=new FrameLayout(this);root.setBackgroundColor(PremiumUi.BG);try{setContentView(root);}catch(Throwable ignored){}}
        root.removeAllViews();LinearLayout p=new LinearLayout(this);p.setOrientation(LinearLayout.VERTICAL);p.setGravity(Gravity.CENTER);p.setPadding(dp(28),dp(20),dp(28),dp(20));p.setBackgroundColor(PremiumUi.BG);
        TextView h=text("ARTITRADE 네이티브 안전모드",22);h.setTypeface(null,Typeface.BOLD);p.addView(h);TextView d=text(e==null?"알 수 없는 오류":e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage()),11);d.setTextColor(Color.rgb(255,145,155));d.setPadding(0,dp(10),0,dp(10));p.addView(d);p.addView(button("화면 다시 구성",true,()->{try{showShell();refresh(false);}catch(Throwable x){}}),new LinearLayout.LayoutParams(dp(240),dp(44)));root.addView(p,new FrameLayout.LayoutParams(-1,-1));
    }

    private void markUiVisible(boolean foreground){
        getSharedPreferences("artitrade_ui_visibility_v087",MODE_PRIVATE)
            .edit().putBoolean("foreground",foreground)
            .putLong("at_ms",System.currentTimeMillis()).apply();
    }
    private void releaseHiddenUiSnapshots(){
        // A hidden Activity has NO reason to pin every imported PC research
        // row and its precomputed histories while the Python engine executes.
        cachedLocalRaw=null;
        cachedLocalFileVersion="";
        cachedLocalParsed=new JSONObject();
        cachedLocalMeaningful=false;
        cachedHubGapRecords=new JSONObject();
        tradeEvidenceCache.keySet().retainAll(expandedTradeEvidenceKeys);
        pendingTradeEvidence.clear();
        pendingResearchExport=null;
        uiSnapshot=new UiSnapshot(new JSONObject(),new HashMap<>(),
            new HashMap<>(),new HashMap<>(),new HashMap<>(),new HashMap<>(),
            0L,0,false);
    }
    @Override public void onTrimMemory(int level){
        super.onTrimMemory(level);
        ProcessHealthV087.trim(this,"ui",level);
        if(level>=android.content.ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN
            &&!isFinishing()){
            releaseHiddenUiSnapshots();
        }else if(level>=android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW){
            tradeEvidenceCache.keySet().retainAll(expandedTradeEvidenceKeys);
            pendingTradeEvidence.clear();
        }
    }
    /** 1.8.8: the whole-ledger import ends the process right after the swap; this shows its result at the next start. */
    private void showLedgerImportNotice(){
        try{
            android.content.SharedPreferences notice=getSharedPreferences("artitrade_import_notice",MODE_PRIVATE);
            final String info=notice.getString("info",null);
            if(info==null)return;
            notice.edit().remove("info").commit();
            new AlertDialog.Builder(this).setTitle("원장 가져오기 완료")
                .setMessage(info+"\n앱을 완전히 다시 시작했습니다. 키움·업비트 키는 백업에 없으니 다시 입력하세요.")
                .setPositiveButton("확인",null).show();
        }catch(Throwable e){try{new RuntimeCrashStore(this).add("ledger_import_notice",e);}catch(Throwable ignored){}}
    }

    @Override protected void onResume(){
        super.onResume();
        showLedgerImportNotice();
        markUiVisible(true);
        ensureBackgroundServiceOnResume();
        main.removeCallbacks(periodic);
        main.postDelayed(periodic,REFRESH_MS);
        main.removeCallbacks(fastPriceViewTicker);
        main.post(fastPriceViewTicker);
        if(drawerOverlay!=null){
            main.removeCallbacks(drawerProgressTicker);
            main.post(drawerProgressTicker);
        }
    }
    @Override protected void onPause(){
        markUiVisible(false);
        persistNavigation();
        main.removeCallbacks(periodic);
        main.removeCallbacks(fastPriceViewTicker);
        main.removeCallbacks(drawerProgressTicker);
        super.onPause();
    }
    @Override protected void onDestroy(){
        markUiVisible(false);
        uiDestroyed=true;
        main.removeCallbacksAndMessages(null);
        io.shutdownNow();
        cachedLocalRaw=null;
        cachedLocalFileVersion="";
        cachedLocalParsed=new JSONObject();
        tradeEvidenceCache.clear();
        super.onDestroy();
    }
}
