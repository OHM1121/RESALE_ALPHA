"""Feature registry. Each module ui/feature_<name>.py has install(win); static imports ensure PyInstaller bundles every feature into the frozen exe."""
import traceback
from . import (
    feature_strategy_board,
    feature_research,
    feature_history,
    feature_shorts,
    feature_system,
)

FEATURES = ["history", "strategy_board", "research", "shorts", "system"]
_MODULES = {
    "strategy_board": feature_strategy_board,
    "research": feature_research,
    "history": feature_history,
    "shorts": feature_shorts,
    "system": feature_system,
}
FAILED = {}

def install_all(win):
    for name in FEATURES:
        try:
            _MODULES[name].install(win)
        except Exception:
            FAILED[name] = traceback.format_exc()
            traceback.print_exc()
