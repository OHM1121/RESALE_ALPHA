import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from artitrade_pc import system_backup, paths

def test_engine_finds_backup_module_when_engine_dir_not_on_path():
    ep = str(paths.engine_python_dir())
    saved = list(sys.path)
    sys.modules.pop("android_daily_paper_backup_v003", None)
    sys.path[:] = [p for p in sys.path if p != ep]
    try:
        fn = system_backup._Engine().due_json
        assert callable(fn)
        assert ep in sys.path
    finally:
        sys.path[:] = saved
