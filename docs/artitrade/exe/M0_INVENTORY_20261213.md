# M0 자동 인벤토리 (tools/artitrade/exe_m0/inventory.py)

Java 파일 67개, 21,572줄

## 1. android.* import: 고유 88종 / 사용 파일 40개

패키지별: `android.graphics` 10종, `android.widget` 10종, `android.app` 9종, `android.os` 9종, `android.view` 7종, `android.content` 6종, `android.net` 5종, `android.webkit` 5종, `android.util` 4종, `android.view.animation` 4종, `android.graphics.drawable` 3종, `com.chaquo.python` 2종, `android.provider` 2종, `android.content.res` 2종, `android.database.sqlite` 2종, `android.security.keystore` 2종, `android.text` 2종, `com.chaquo.python.android` 1종, `android.animation` 1종, `android.database` 1종, `android.net.wifi` 1종

| import | 파일 수 | 첫 위치 |
|---|---|---|
| `android.content.Context` | 34 | AiAnalysisVisualV040.java:3 |
| `android.graphics.Color` | 17 | AiAnalysisVisualV040.java:5 |
| `android.view.View` | 16 | AiAnalysisVisualV040.java:8 |
| `android.graphics.Paint` | 15 | AiAnalysisVisualV040.java:6 |
| `android.graphics.RectF` | 15 | AiAnalysisVisualV040.java:7 |
| `android.graphics.Canvas` | 14 | AiAnalysisVisualV040.java:4 |
| `android.content.SharedPreferences` | 9 | BrokerSecretStore.java:4 |
| `android.util.Base64` | 7 | BrokerApiProbe.java:15 |
| `android.os.Build` | 6 | HubService.java:9 |
| `android.provider.Settings` | 6 | HoldingsOverviewUi.java:10 |
| `android.view.Gravity` | 6 | HoldingsOverviewUi.java:11 |
| `android.widget.LinearLayout` | 6 | HoldingsOverviewUi.java:14 |
| `android.widget.TextView` | 6 | HoldingsOverviewUi.java:15 |
| `android.graphics.Path` | 5 | ArtitradeVisualViews.java:7 |
| `android.graphics.Typeface` | 5 | HoldingsOverviewUi.java:9 |
| `android.view.animation.DecelerateInterpolator` | 5 | HoldingsOverviewUi.java:13 |
| `com.chaquo.python.Python` | 5 | DailyRecoveryV003.java:6 |
| `android.animation.ValueAnimator` | 4 | HoldingsOverviewUi.java:3 |
| `android.content.Intent` | 4 | HubService.java:8 |
| `android.graphics.LinearGradient` | 4 | AiEvidenceVisualV046.java:6 |
| `android.graphics.Shader` | 4 | AiEvidenceVisualV046.java:9 |
| `com.chaquo.python.android.AndroidPlatform` | 4 | DailyRecoveryV003.java:7 |
| `android.os.Handler` | 3 | MainActivity.java:32 |
| `android.os.Looper` | 3 | MainActivity.java:33 |
| `android.view.MotionEvent` | 3 | PremiumUi.java:14 |
| `android.app.Activity` | 2 | MainActivity.java:3 |
| `android.app.AlertDialog` | 2 | MainActivity.java:4 |
| `android.app.Notification` | 2 | HubService.java:3 |
| `android.app.NotificationChannel` | 2 | HubService.java:4 |
| `android.app.NotificationManager` | 2 | HubService.java:5 |
| `android.app.Service` | 2 | HubService.java:7 |
| `android.database.Cursor` | 2 | MarketResearchScoreLookup.java:3 |
| `android.database.sqlite.SQLiteDatabase` | 2 | MarketResearchScoreLookup.java:4 |
| `android.graphics.drawable.GradientDrawable` | 2 | PremiumUi.java:11 |
| `android.net.ConnectivityManager` | 2 | NetworkEnvironmentV0330.java:4 |
| `android.net.Network` | 2 | NetworkEnvironmentV0330.java:6 |
| `android.net.NetworkCapabilities` | 2 | NetworkEnvironmentV0330.java:7 |
| `android.net.Uri` | 2 | MainActivity.java:17 |
| `android.os.Bundle` | 2 | MainActivity.java:5 |
| `android.os.IBinder` | 2 | HubService.java:10 |
| `android.os.PowerManager` | 2 | NetworkEnvironmentV0330.java:8 |
| `android.provider.DocumentsContract` | 2 | MainActivity.java:36 |
| `android.util.Log` | 2 | HubServer.java:3 |
| `android.util.TypedValue` | 2 | StrategyBoardUi.java:12 |
| `android.view.ViewGroup` | 2 | MainActivity.java:22 |
| `android.view.animation.PathInterpolator` | 2 | IntegratedBoardUi.java:14 |
| `android.webkit.JavascriptInterface` | 2 | MainActivity.java:31 |
| `android.webkit.WebView` | 2 | MainActivity.java:18 |
| `android.webkit.WebViewClient` | 2 | MainActivity.java:19 |
| `android.widget.Button` | 2 | MainActivity.java:26 |
| `android.widget.EditText` | 2 | MainActivity.java:27 |
| `android.widget.FrameLayout` | 2 | MainActivity.java:29 |
| `android.widget.ScrollView` | 2 | MainActivity.java:30 |
| `android.app.ActivityManager` | 1 | ProcessHealthV087.java:3 |
| `android.app.ApplicationExitInfo` | 1 | ProcessHealthV087.java:4 |
| `android.app.PendingIntent` | 1 | HubService.java:6 |
| `android.content.ClipData` | 1 | MainActivity.java:7 |
| `android.content.ClipboardManager` | 1 | MainActivity.java:8 |
| `android.content.ContentValues` | 1 | SyncStore.java:7 |
| `android.content.res.ColorStateList` | 1 | PremiumUi.java:4 |
| `android.content.res.Configuration` | 1 | MainActivity.java:11 |
| `android.database.sqlite.SQLiteOpenHelper` | 1 | SyncStore.java:6 |
| `android.graphics.Insets` | 1 | MainActivity.java:13 |
| `android.graphics.PathMeasure` | 1 | ShortBoardUi.java:10 |
| `android.graphics.drawable.Drawable` | 1 | PremiumUi.java:10 |
| `android.graphics.drawable.RippleDrawable` | 1 | PremiumUi.java:12 |
| `android.net.LinkProperties` | 1 | NetworkEnvironmentV0330.java:5 |
| `android.net.wifi.WifiManager` | 1 | UnifiedTradingService.java:12 |
| `android.os.Debug` | 1 | ProcessHealthV087.java:8 |
| `android.os.Process` | 1 | ProcessHealthV087.java:9 |
| `android.os.SystemClock` | 1 | UnifiedVisualActivity.java:15 |
| `android.security.keystore.KeyGenParameterSpec` | 1 | SecureBox.java:5 |
| `android.security.keystore.KeyProperties` | 1 | SecureBox.java:6 |
| `android.text.Editable` | 1 | UnifiedVisualActivity.java:18 |
| `android.text.TextWatcher` | 1 | UnifiedVisualActivity.java:19 |
| `android.util.AtomicFile` | 1 | LargeRecordStoreV087.java:4 |
| `android.view.GestureDetector` | 1 | ResearchScoreMatrixView.java:9 |
| `android.view.WindowInsets` | 1 | MainActivity.java:15 |
| `android.view.WindowInsetsController` | 1 | MainActivity.java:16 |
| `android.view.animation.OvershootInterpolator` | 1 | ShortBoardUi.java:19 |
| `android.view.animation.TranslateAnimation` | 1 | UnifiedVisualActivity.java:23 |
| `android.webkit.WebResourceRequest` | 1 | MainActivity.java:20 |
| `android.webkit.WebSettings` | 1 | MainActivity.java:21 |
| `android.widget.CheckBox` | 1 | UnifiedVisualActivity.java:25 |
| `android.widget.HorizontalScrollView` | 1 | UnifiedVisualActivity.java:28 |
| `android.widget.PopupMenu` | 1 | UnifiedVisualActivity.java:31 |
| `android.widget.ProgressBar` | 1 | UnifiedVisualActivity.java:30 |
| `com.chaquo.python.PyObject` | 1 | StrategyRuntimeBridge.java:9 |

## 2. callAttr: 이름 고정 호출 고유 31종 / 총 39곳 (변수 이름 호출 0곳 별도)

| 이름 | 호출 수 | 위치(최대 4) |
|---|---|---|
| `run_json` | 6 | LedgerAntiRollbackV002:45, LedgerAntiRollbackV002:88, LedgerAntiRollbackV002:116, LedgerAntiRollbackV002:138 |
| `make_bundle` | 2 | UnifiedVisualActivity:6963, UnifiedVisualActivity:7099 |
| `set_live` | 2 | StrategyRuntimeBridge:332, StrategyRuntimeBridge:346 |
| `snapshot` | 2 | StrategyRuntimeBridge:186, StrategyRuntimeBridge:271 |
| `analyze` | 1 | UnifiedVisualActivity:7840 |
| `apply` | 1 | StrategyRuntimeBridge:276 |
| `apply_saved` | 1 | StrategyRuntimeBridge:74 |
| `broker_sells_v008` | 1 | StrategyRuntimeBridge:283 |
| `build_reports` | 1 | UnifiedVisualActivity:6959 |
| `due_json` | 1 | UnifiedTradingService:1214 |
| `dump_threads_v0310` | 1 | StrategyRuntimeBridge:211 |
| `gmo_immediate_buy_v145` | 1 | StrategyRuntimeBridge:319 |
| `hub_records` | 1 | StrategyRuntimeBridge:259 |
| `hub_records_ui` | 1 | StrategyRuntimeBridge:250 |
| `insert` | 1 | StrategyRuntimeBridge:56 |
| `ledger_audit` | 1 | StrategyRuntimeBridge:265 |
| `lookup_batch` | 1 | UnifiedVisualActivity:5549 |
| `manual_paper_sell` | 1 | StrategyRuntimeBridge:293 |
| `prepare` | 1 | UnifiedTradingService:1242 |
| `price_snapshot_v089` | 1 | StrategyRuntimeBridge:196 |
| `reset_once_json` | 1 | UnifiedVisualActivity:9981 |
| `restore_json` | 1 | UnifiedVisualActivity:6678 |
| `run_once` | 1 | LedgerAntiRollbackV002:78 |
| `score_snapshot_v005` | 1 | StrategyRuntimeBridge:220 |
| `set_network_v092` | 1 | StrategyRuntimeBridge:232 |
| `set_trend_manual` | 1 | StrategyRuntimeBridge:303 |
| `start` | 1 | StrategyRuntimeBridge:62 |
| `stop` | 1 | StrategyRuntimeBridge:354 |
| `strategy_pause_v0730` | 1 | StrategyRuntimeBridge:311 |
| `validate_backup_json` | 1 | DailyRecoveryV003:99 |
| `verify_json` | 1 | LedgerAntiRollbackV002:208 |

## 3. 애니메이션·타이밍 (심볼 109곳)

| 파일:줄 | 심볼 | 코드 |
|---|---|---|
| HoldingsOverviewUi:86 | animate | `root.animate().alpha(1f).translationY(0f).setDuration(360).setInterpolator(new DecelerateI` |
| HoldingsOverviewUi:86 | setDuration | `root.animate().alpha(1f).translationY(0f).setDuration(360).setInterpolator(new DecelerateI` |
| HoldingsOverviewUi:86 | DecelerateInterpolator | `root.animate().alpha(1f).translationY(0f).setDuration(360).setInterpolator(new DecelerateI` |
| HoldingsOverviewUi:120 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| HoldingsOverviewUi:121 | setDuration | `a.setDuration(650);` |
| HoldingsOverviewUi:122 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| HoldingsOverviewUi:168 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| HoldingsOverviewUi:169 | setDuration | `a.setDuration(900);` |
| HoldingsOverviewUi:170 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.5f));` |
| IntegratedBoardUi:137 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| IntegratedBoardUi:138 | setDuration | `a.setDuration(650);` |
| IntegratedBoardUi:139 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| IntegratedBoardUi:152 | animate | `v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index,` |
| IntegratedBoardUi:152 | setDuration | `v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index,` |
| IntegratedBoardUi:153 | PathInterpolator | `.setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();` |
| IntegratedBoardUi:496 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(from, to);` |
| IntegratedBoardUi:497 | setDuration | `a.setDuration(720);` |
| IntegratedBoardUi:498 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.7f));` |
| IntegratedBoardUi:555 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(from, end);` |
| IntegratedBoardUi:556 | setDuration | `a.setDuration(800);` |
| IntegratedBoardUi:557 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| IntegratedBoardUi:624 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| IntegratedBoardUi:625 | setDuration | `a.setDuration(760);` |
| IntegratedBoardUi:626 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| MainActivity:65 | postDelayed | `dashboardHandler.postDelayed(this,20000);` |
| MainActivity:102 | postDelayed | `new Handler(getMainLooper()).postDelayed(this::showHub,350);` |
| MainActivity:365 | postDelayed | `new android.os.Handler(getMainLooper()).postDelayed(this::showHub,700);` |
| MainActivity:369 | postDelayed | `new android.os.Handler(getMainLooper()).postDelayed(this::showHub,500);` |
| MainActivity:650 | postDelayed | `dashboardHandler.postDelayed(periodicDashboardRefresh,20000);` |
| PremiumUi:42 | RippleDrawable | `return new RippleDrawable(ColorStateList.valueOf(Color.argb(39,207,220,242)),base,mask);` |
| PremiumUi:58 | animate | `v.animate().cancel();` |
| PremiumUi:59 | animate | `v.animate().scaleX(pressed?.975f:1f).scaleY(pressed?.975f:1f)` |
| PremiumUi:61 | DecelerateInterpolator | `.setInterpolator(new DecelerateInterpolator())` |
| PremiumUi:62 | setDuration | `.setDuration(pressed?85:155).start();` |
| PremiumUi:76 | animate | `v.animate().alpha(1f).translationY(0f).setDuration(165)` |
| PremiumUi:76 | setDuration | `v.animate().alpha(1f).translationY(0f).setDuration(165)` |
| PremiumUi:77 | DecelerateInterpolator | `.setInterpolator(new DecelerateInterpolator()).start();` |
| ShortBoardUi:126 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| ShortBoardUi:127 | setDuration | `a.setDuration(650);` |
| ShortBoardUi:128 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| ShortBoardUi:137 | animate | `v.animate().alpha(1f).translationY(0f).setStartDelay(index * 45L).setDuration(380)` |
| ShortBoardUi:137 | setDuration | `v.animate().alpha(1f).translationY(0f).setStartDelay(index * 45L).setDuration(380)` |
| ShortBoardUi:138 | DecelerateInterpolator | `.setInterpolator(new DecelerateInterpolator(1.8f)).start();` |
| ShortBoardUi:150 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofInt(1, target);` |
| ShortBoardUi:151 | setDuration | `a.setDuration(320);` |
| ShortBoardUi:152 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.5f));` |
| ShortBoardUi:175 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofInt(child.getHeight(), 0);` |
| ShortBoardUi:176 | setDuration | `a.setDuration(240);` |
| ShortBoardUi:177 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.4f));` |
| ShortBoardUi:395 | animate | `child.animate().alpha(1f).setDuration(260).start();` |
| ShortBoardUi:395 | setDuration | `child.animate().alpha(1f).setDuration(260).start();` |
| ShortBoardUi:588 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(from, to);` |
| ShortBoardUi:589 | setDuration | `a.setDuration(720);` |
| ShortBoardUi:590 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.7f));` |
| ShortBoardUi:646 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| ShortBoardUi:647 | setDuration | `a.setDuration(900);` |
| ShortBoardUi:648 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.4f));` |
| StrategyBoardUi:121 | ValueAnimator | `ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);` |
| StrategyBoardUi:122 | setDuration | `a.setDuration(650);` |
| StrategyBoardUi:123 | DecelerateInterpolator | `a.setInterpolator(new DecelerateInterpolator(1.6f));` |
| StrategyBoardUi:139 | animate | `v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index,` |
| StrategyBoardUi:139 | setDuration | `v.animate().alpha(1f).translationY(0f).scaleX(1f).scaleY(1f).setStartDelay(Math.min(index,` |
| StrategyBoardUi:140 | PathInterpolator | `.setInterpolator(new PathInterpolator(0.2f, 0.8f, 0.2f, 1f)).start();` |
| StrategyBoardUi:275 | animate | `line.animate().alpha(1f).setStartDelay(260L + i * 110L).setDuration(420).setInterpolator(n` |
| StrategyBoardUi:275 | setDuration | `line.animate().alpha(1f).setStartDelay(260L + i * 110L).setDuration(420).setInterpolator(n` |
| StrategyBoardUi:275 | PathInterpolator | `line.animate().alpha(1f).setStartDelay(260L + i * 110L).setDuration(420).setInterpolator(n` |
| StrategyBoardUi:445 | animate | `box.animate().alpha(1f).translationY(0f).setDuration(320).setInterpolator(new PathInterpol` |
| StrategyBoardUi:445 | setDuration | `box.animate().alpha(1f).translationY(0f).setDuration(320).setInterpolator(new PathInterpol` |
| StrategyBoardUi:445 | PathInterpolator | `box.animate().alpha(1f).translationY(0f).setDuration(320).setInterpolator(new PathInterpol` |
| UnifiedVisualActivity:214 | postDelayed | `main.postDelayed(this,DRAWER_PROGRESS_REFRESH_MS);` |
| UnifiedVisualActivity:263 | postDelayed | `main.postDelayed(this,FAST_PRICE_VIEW_MS);` |
| UnifiedVisualActivity:339 | postDelayed | `main.postDelayed(this,REFRESH_MS);` |
| UnifiedVisualActivity:439 | postDelayed | `main.postDelayed(this::preloadWatchdog,` |
| UnifiedVisualActivity:445 | postDelayed | `if(!preloadScreenReady)main.postDelayed(this::startupReadinessTick,500);` |
| UnifiedVisualActivity:446 | postDelayed | `main.postDelayed(()->{` |
| UnifiedVisualActivity:632 | postDelayed | `main.postDelayed(this::startupReadinessTick,900);` |
| UnifiedVisualActivity:1093 | postDelayed | `main.postDelayed(()->refresh(false),450);` |
| UnifiedVisualActivity:1094 | postDelayed | `main.postDelayed(this::autoProbeBroker,900);` |
| UnifiedVisualActivity:1419 | postDelayed | `TextView opRow=text("운용 설정   ·   전 전략 시드 / 최대보유",12);opRow.setTypeface(null,Typeface.BOLD)` |
| UnifiedVisualActivity:1422 | postDelayed | `pauseRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::openStrategyP` |
| UnifiedVisualActivity:1427 | postDelayed | `backupRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::requestFullL` |
| UnifiedVisualActivity:1431 | postDelayed | `importRow.setOnClickListener(v->{closeSettingsDrawer();main.postDelayed(this::requestLedge` |
| UnifiedVisualActivity:1434 | postDelayed | `TextView scoreRow=text("엔진 점수 비교   ·   미선정 후보 포함",12);scoreRow.setTypeface(null,Typeface.B` |
| UnifiedVisualActivity:1439 | postDelayed | `page="policyHistory";closeSettingsDrawer();main.postDelayed(this::showShell,190);` |
| UnifiedVisualActivity:1611 | TranslateAnimation | `TranslateAnimation anim=new TranslateAnimation(width,0,0,0);anim.setDuration(220);scroll.s` |
| UnifiedVisualActivity:1611 | setDuration | `TranslateAnimation anim=new TranslateAnimation(width,0,0,0);anim.setDuration(220);scroll.s` |
| UnifiedVisualActivity:1621 | TranslateAnimation | `TranslateAnimation anim=new TranslateAnimation(0,dp(380),0,0);anim.setDuration(180);` |
| UnifiedVisualActivity:1621 | setDuration | `TranslateAnimation anim=new TranslateAnimation(0,dp(380),0,0);anim.setDuration(180);` |
| UnifiedVisualActivity:1641 | postDelayed | `main.postDelayed(()->refresh(false),3500);` |
| UnifiedVisualActivity:1924 | postDelayed | `main.postDelayed(()->refresh(true),1100);` |
| UnifiedVisualActivity:2945 | animate | `card.animate().alpha(1f).translationY(0f).setStartDelay(i*26L).setDuration(220L)` |
| UnifiedVisualActivity:2945 | setDuration | `card.animate().alpha(1f).translationY(0f).setStartDelay(i*26L).setDuration(220L)` |
| UnifiedVisualActivity:2946 | DecelerateInterpolator | `.setInterpolator(new android.view.animation.DecelerateInterpolator()).start();` |
| UnifiedVisualActivity:6349 | postDelayed | `main.postDelayed(()->showManualPaperResult(requestId,0),1100);` |
| UnifiedVisualActivity:6372 | postDelayed | `main.postDelayed(()->showManualPaperResult(requestId,attempt+1),1300);` |
| UnifiedVisualActivity:6711 | postDelayed | `main.postDelayed(()->android.os.Process.killProcess(android.os.Process.myPid()),700);` |
| UnifiedVisualActivity:9098 | postDelayed | `main.postDelayed(()->refresh(false),1200);` |
| UnifiedVisualActivity:9525 | postDelayed | `main.postDelayed(()->refresh(false),2900);` |
| UnifiedVisualActivity:9548 | postDelayed | `try{Intent i=new Intent(this,UnifiedTradingService.class);i.setAction(UnifiedTradingServic` |
| UnifiedVisualActivity:9597 | postDelayed | `main.postDelayed(()->{` |
| UnifiedVisualActivity:9616 | postDelayed | `main.postDelayed(()->showStrategyPauseDialog(null),1100);` |
| UnifiedVisualActivity:9634 | postDelayed | `main.postDelayed(()->{syncStrategyPauseDialog();render();},1100);      // 1.4.2: the dashb` |
| UnifiedVisualActivity:9798 | postDelayed | `main.postDelayed(()->{` |
| UnifiedVisualActivity:9800 | postDelayed | `if(drawerOverlay!=null){closeSettingsDrawer();main.postDelayed(this::openSettingsDrawer,22` |
| UnifiedVisualActivity:9815 | postDelayed | `main.postDelayed(()->refresh(false),2300);` |
| UnifiedVisualActivity:9943 | postDelayed | `if(drawerOverlay!=null){closeSettingsDrawer();main.postDelayed(this::openSettingsDrawer,22` |
| UnifiedVisualActivity:9999 | postDelayed | `main.postDelayed(this::recreate,200);` |
| UnifiedVisualActivity:10040 | postDelayed | `main.postDelayed(()->{try{Intent i=new Intent(this,UnifiedTradingService.class);i.setActio` |
| UnifiedVisualActivity:10085 | postDelayed | `main.postDelayed(periodic,REFRESH_MS);` |

## 4. View/Layout/Drawable 상속 클래스 29개 (onDraw 포함 파일 표시)

| 클래스 | 부모 | 파일:줄 | 파일에 onDraw |
|---|---|---|---|
| AiReturnCompareV040 | View | AiAnalysisVisualV040:13 | 예 |
| AiEvidenceFlowV046 | View | AiEvidenceVisualV046:16 | 예 |
| AiFeatureCoverageV046 | View | AiEvidenceVisualV046:105 | 예 |
| DonutMetricView | View | ArtitradeVisualViews:17 | 예 |
| HorizontalStrategyBarsView | View | ArtitradeVisualViews:45 | 예 |
| PnlSparklineView | View | ArtitradeVisualViews:79 | 예 |
| MetricProgressView | View | ArtitradeVisualViews:238 | 예 |
| TimeframePerformanceGridView | View | ArtitradeVisualViews:253 | 예 |
| TimeframeAccountFlowView | View | ArtitradeVisualViews:313 | 예 |
| Donut | View | HoldingsOverviewUi:142 | 예 |
| WinBar | View | IntegratedBoardUi:387 | 예 |
| Bar | View | IntegratedBoardUi:475 | 예 |
| Ring | View | IntegratedBoardUi:522 | 예 |
| RuleColumns | View | IntegratedBoardUi:582 | 예 |
| SegmentBarView | View | IntegratedVisualViews:44 | 예 |
| ReturnGaugeView | View | IntegratedVisualViews:115 | 예 |
| SignedAmountBarView | View | IntegratedVisualViews:159 | 예 |
| TradeCycleView | View | IntegratedVisualViews:187 | 예 |
| PnlSplitView | View | IntegratedVisualViews:272 | 예 |
| PriceLadderView | View | IntegratedVisualViews:336 | 예 |
| MarketRegimeGraphicView | View | MarketRegimeGraphicView:13 | 예 |
| PremiumIconView | View | PremiumUi:82 | 예 |
| ResearchScoreMatrixView | View | ResearchScoreMatrixView:15 | 예 |
| BarView | View | ShortBoardUi:566 | 예 |
| SparkView | View | ShortBoardUi:618 | 예 |
| Glyph | View | StrategyBoardUi:467 | 예 |
| Glyph | View | StrategyInsights:76 | 예 |
| TradeGeometryView | View | TradeGeometryView:15 | 예 |
| TradeRangeView | View | TradeRangeView:11 | 예 |
