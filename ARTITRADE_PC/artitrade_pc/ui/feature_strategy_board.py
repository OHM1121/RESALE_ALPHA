"""Strategy boards (StrategyBoardUi / renderHome / StrategyInsights / StrategyPattern): replaces the first simple strategy pages with the phone's boards."""
from . import strategy_board_pages as SB
from .. import strategy_board_model as B

def install(win):
    for m in ("stock", "coin"):
        for s, title in B.strategy_list(m):
            key = f"{m}/{s}"
            if key not in win.pages or B.is_short(s): continue                      # the virtual shorts have their own board (feature_shorts)
            page = SB.StrategyBoardPage(m, s, win.nav_titles.get(key, title)); win.replace_page(key, page)
            page.set_store(getattr(win, "history_store", None))
            page.navigate.connect(win.go)
            if hasattr(win, "open_policy_for_position"): page.policy_requested.connect(lambda pos, mk, src: win.open_policy_for_position(pos, mk, src))
