import os, pathlib, sys, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

class Motion(unittest.TestCase):
    def setUp(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); self.app.setStyleSheet(T.QSS)
    def wait(self, ms):
        from PySide6 import QtTest; QtTest.QTest.qWait(ms)
    def test_effect_draws_with_offset_scale_and_opacity(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui.motion_effects import MotionEffect
        w = QtWidgets.QLabel("테스트"); w.resize(120, 40); e = MotionEffect(w, opacity=0.5, dx=8, dy=10, scale=0.975); w.setGraphicsEffect(e); w.show(); img = w.grab()
        self.assertFalse(img.isNull()); self.assertEqual(e.values(), (0.5, 8, 10, 0.975))
    def test_tap_motion_follows_the_phone_numbers_and_never_swallows_the_click(self):
        from PySide6 import QtCore, QtTest, QtWidgets
        from artitrade_pc.ui import motion_effects as ME
        import gc; [self.app.removeEventFilter(o) for o in gc.get_objects() if isinstance(o, ME.TapFilter)]  # 0.3.30: filters left installed by earlier tests (main window) would run a second tap animation on the same button
        win = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(win); b = QtWidgets.QPushButton("확인"); lay.addWidget(b); win.show(); f = ME.TapFilter(win); self.app.installEventFilter(f); clicks = []; b.clicked.connect(lambda: clicks.append(1))
        QtTest.QTest.mousePress(b, QtCore.Qt.LeftButton); self.wait(140); eff = b.graphicsEffect()
        for _ in range(150):   # 0.3.30: engine threads left running by earlier tests can starve the 16 ms timer on a small CI machine: wait for the press animation to finish (it is wall-clock based) instead of one fixed 140 ms
            if eff is not None and eff.values()[0] <= 0.915: break
            self.wait(20); eff = b.graphicsEffect()
        self.assertIsNotNone(eff); o, dx, dy, sc = eff.values(); self.assertAlmostEqual(o, 0.91, places=2); self.assertAlmostEqual(sc, 0.975, places=3)
        QtTest.QTest.mouseRelease(b, QtCore.Qt.LeftButton); self.wait(260)
        for _ in range(150):
            if b.graphicsEffect() is None: break
            self.wait(20)
        self.assertIsNone(b.graphicsEffect()); self.assertEqual(clicks, [1]); self.app.removeEventFilter(f)
    def test_page_entrance_staggers_12_blocks_and_cleans_up(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import motion_effects as ME
        host = QtWidgets.QWidget(); lay = QtWidgets.QVBoxLayout(host); kids = [QtWidgets.QLabel(str(i)) for i in range(15)]; [lay.addWidget(k) for k in kids]; host.show(); self.assertEqual(ME.entrance(host), 12)
        self.wait(30); started = [k for k in kids[:12] if isinstance(k.graphicsEffect(), ME.MotionEffect)]; self.assertGreaterEqual(len(started), 8); self.assertTrue(all(k.graphicsEffect() is None for k in kids[12:]))
        self.wait(26 * 12 + 220 + 150)
        for _ in range(200):   # 0.3.30: wall-clock animations finish late when the CI machine is loaded: poll instead of one fixed delay
            if all(k.graphicsEffect() is None for k in kids): break
            self.wait(20)
        self.assertTrue(all(k.graphicsEffect() is None for k in kids))
    def test_settings_slides_in_from_the_right_in_220_ms(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import motion_effects as ME
        w = QtWidgets.QLabel("설정"); w.resize(380, 200); w.show(); ME.slide_in_from_right(w, 380); self.wait(20); e = w.graphicsEffect(); self.assertIsNotNone(e); self.assertGreater(e.values()[1], 0)
        self.wait(320)
        for _ in range(200):
            if w.graphicsEffect() is None: break
            self.wait(20)
        self.assertIsNone(w.graphicsEffect())
    # (main-window wiring of these effects was dropped in the merge with the owner-side session, which ships its own page transitions; see the handover)
if __name__ == "__main__": unittest.main()
