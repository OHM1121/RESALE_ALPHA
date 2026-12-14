"""Strategy boards (StrategyBoardUi / renderHome / StrategyInsights / StrategyPattern), the integrated home (IntegratedBoardUi) and the integrated holdings page
(renderIntegratedPositions + HoldingsOverviewUi): replaces the first simple pages with the phone's boards. The virtual-short nav entries are listed only while something is held in them."""
from PySide6 import QtCore
from . import strategy_board_pages as SB
from .. import strategy_board_model as B

SHORT_KEYS = ("coin/sref", "coin/sma")

def short_nav_visible(totals, current, key):
    """strategyListHeld: a virtual short (기준봉(S) / MA(S)) is reachable only while a position or a waiting order of it is open (never from the dashboard); the open page stays reachable."""
    st = totals.get(("coin", key.split("/", 1)[1]))
    return bool(st is not None and (st.positions or st.pending)) or current == key

def install(win):
    open_policy = lambda pos, mk, src: win.open_policy_for_position(pos, mk, src) if hasattr(win, "open_policy_for_position") else None
    for m in ("stock", "coin"):
        for s, title in B.strategy_list(m):
            key = f"{m}/{s}"
            if key not in win.pages or B.is_short(s): continue                      # the virtual shorts have their own board (feature_shorts)
            page = SB.StrategyBoardPage(m, s, win.nav_titles.get(key, title)); win.replace_page(key, page)
            page.navigate.connect(win.go); page.policy_requested.connect(open_policy)
    home = SB.HomeBoardPage(); win.replace_page("home", home); home.open_strategy.connect(lambda m, s: win.go(f"{m}/{s}") if f"{m}/{s}" in win.pages else None)
    holdings = SB.HoldingsBoardPage(); win.replace_page("holdings", holdings); holdings.policy_requested.connect(open_policy)
    def sync_short_nav(d=None):
        d = d or getattr(win.hub, "last", None)
        if not d: return
        try: totals = SB.board_data(d)[0]
        except Exception: return
        for key in SHORT_KEYS:
            btn = win.btns.get(key)
            if btn is not None: btn.setVisible(short_nav_visible(totals, win.current, key))
    win.sync_short_nav = sync_short_nav; win.hub.updated.connect(sync_short_nav)
    QtCore.QTimer.singleShot(0, sync_short_nav)                                       # after every feature has added its pages
