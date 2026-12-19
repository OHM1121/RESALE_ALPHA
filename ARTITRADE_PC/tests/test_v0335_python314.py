"""0.3.35: the EXE is built with Python 3.14 (native Windows lock waits; 3.11's emulated condition variable spun on every GIL take)."""
import os, pathlib, re, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class Python314Build(unittest.TestCase):
    def test_workflow_builds_with_314(self):
        wf = (ROOT / ".github" / "workflows" / "artitrade-pc-exe.yml").read_text(encoding="utf-8")
        self.assertRegex(wf, r"python-version:\s*'3\.14'")
        self.assertNotRegex(wf, r"python-version:\s*'3\.11'")

    @unittest.skipUnless(os.environ.get("CI") == "true", "build machine only")
    def test_build_interpreter_is_314(self):
        self.assertGreaterEqual(sys.version_info[:2], (3, 14))

    def test_engine_diag_records_interpreter(self):
        src = (ROOT / "ARTITRADE_ANDROID/app/src/main/python/runtime_diag_v104.py").read_text(encoding="utf-8")
        self.assertIn('row["python"] = sys.version.split()[0]', src)


if __name__ == "__main__":
    unittest.main()
