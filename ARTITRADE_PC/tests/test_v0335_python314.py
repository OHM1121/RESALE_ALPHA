"""0.3.35: Python 3.14 was tried for the EXE (native Windows lock waits) and put back to 3.11: on the build machine 3.14 hung for 25 min
inside QApplication.setStyleSheet (test_motion_effects setUp) with the engine threads of earlier tests alive - twice, at different tests.
0.3.36: the EXE is built with 3.13 - CPython 3.13 already uses native Windows condition variables for the GIL (_PY_EMULATED_WIN_CV 0; 3.12 and
older emulate them and spin), and the full PC suite including test_motion_effects passes on 3.13. The engine diagnostics record the interpreter."""
import os, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class BuildInterpreter(unittest.TestCase):
    def test_workflow_builds_with_313(self):
        wf = (ROOT / ".github" / "workflows" / "artitrade-pc-exe.yml").read_text(encoding="utf-8")
        self.assertRegex(wf, r"python-version:\s*'3\.13'")

    def test_hung_tests_dump_their_stacks(self):
        wf = (ROOT / ".github" / "workflows" / "artitrade-pc-exe.yml").read_text(encoding="utf-8")
        self.assertIn("dump_traceback_later", wf)

    @unittest.skipUnless(os.environ.get("CI") == "true", "build machine only")
    def test_build_interpreter_is_313(self):
        self.assertEqual(sys.version_info[:2], (3, 13))

    def test_engine_diag_records_interpreter(self):
        src = (ROOT / "ARTITRADE_ANDROID/app/src/main/python/runtime_diag_v104.py").read_text(encoding="utf-8")
        self.assertIn('row["python"] = sys.version.split()[0]', src)


if __name__ == "__main__":
    unittest.main()
