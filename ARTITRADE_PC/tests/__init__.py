"""Test package. On Windows a test that starts the engine cannot delete its data folder (SQLite files are still open), and each full run left about
1.5 GB behind (856 folders / 27 GB had piled up by 12-21). Every test therefore works inside one folder, which the next test process empties first."""
import os
import shutil
import tempfile

_BOX = os.path.join(tempfile.gettempdir(), "artitrade_pc_tests")
shutil.rmtree(_BOX, ignore_errors=True)
os.makedirs(_BOX, exist_ok=True)
tempfile.tempdir = _BOX                        # TemporaryDirectory() / mkdtemp() of this process
os.environ["TMP"] = os.environ["TEMP"] = _BOX  # and of the processes it starts
