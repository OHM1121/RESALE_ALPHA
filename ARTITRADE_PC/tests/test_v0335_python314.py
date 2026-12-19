"""0.3.35: Python 3.14 was tried for the EXE (native Windows lock waits) and put back to 3.11: on the build machine 3.14 hung for 25 min
inside QApplication.setStyleSheet (test_motion_effects setUp) with the engine threads of earlier tests alive - twice, at different tests.
Until that hang is explained the EXE stays on 3.11. The engine diagnostics record the interpreter so a later switch can be checked."""
import os, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class BuildInterpreter(unittest.TestCase):
    def test_workflow_builds_with_311_until_the_314_hang_is_explained(self):
        wf = (ROOT / ".github" / "workflows" / "artitrade-pc-exe.yml").read_text(encoding="utf-8")
        self.assertRegex(wf, r"python-version:\s*'3\.11'")

    def test_hung_tests_dump_their_stacks(self):
        wf = (ROOT / ".github" / "workflows" / "artitrade-pc-exe.yml").read_text(encoding="utf-8")
        self.assertIn("dump_traceback_later", wf)

    @unittest.skipUnless(os.environ.get("CI") == "true", "build machine only")
    def test_build_interpreter_is_311(self):
        self.assertEqual(sys.version_info[:2], (3, 11))

    def test_engine_diag_records_interpreter(self):
        src = (ROOT / "ARTITRADE_ANDROID/app/src/main/python/runtime_diag_v104.py").read_text(encoding="utf-8")
        self.assertIn('row["python"] = sys.version.split()[0]', src)


if __name__ == "__main__":
    unittest.main()
