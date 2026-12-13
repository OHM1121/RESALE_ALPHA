"""Feature registry. Each name is a module ui/feature_<name>.py with install(win); it adds its own pages with win.add_page(...), top-bar buttons with
win.add_topbar_button(...) and may read win.hub / win.bridge / win.secrets / win.actions. A failing feature must not stop the program: the error is shown in the 오류 page."""
import importlib, traceback
FEATURES = ["strategy_board", "research", "history", "shorts", "system"]
FAILED = {}
def install_all(win):
    for name in FEATURES:
        try: importlib.import_module(f"{__package__}.feature_{name}").install(win)
        except ModuleNotFoundError as e:
            if f"feature_{name}" not in str(e): FAILED[name] = traceback.format_exc()
        except Exception: FAILED[name] = traceback.format_exc(); traceback.print_exc()
