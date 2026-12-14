"""Regression (owner screenshot 2026-12-14): the new-install dialog showed white text on a light system background = unreadable. Every dialog kind must be dark with light, readable text."""
import os, pathlib, sys, unittest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

def lum(rgb): r, g, b = [c / 255 for c in rgb]; return 0.2126 * r + 0.7152 * g + 0.0722 * b

class Contrast(unittest.TestCase):
    def _check(self, widget):
        from PySide6 import QtWidgets, QtGui
        widget.show(); QtWidgets.QApplication.processEvents(); img = widget.grab().toImage(); w, h = img.width(), img.height()
        lums = sorted(lum((c.red(), c.green(), c.blue())) for c in (img.pixelColor(x, y) for y in range(0, h, 3) for x in range(0, w, 3)))
        bg, text = lums[len(lums) // 2], lums[int(len(lums) * 0.995)]
        self.assertLess(bg, 0.2, "background must be dark"); self.assertGreater(text - bg, 0.35, "text must contrast with the background")
    def test_message_box_with_three_buttons(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        box = QtWidgets.QMessageBox(); box.setText("이 PC에는 아직 원장이 없습니다.\n\n· 폰의 '전체 원장 백업'이 있으면 [원장 가져오기]를 고르세요.")
        for t, r in (("원장 가져오기…", QtWidgets.QMessageBox.AcceptRole), ("새 원장으로 시작", QtWidgets.QMessageBox.DestructiveRole), ("나중에", QtWidgets.QMessageBox.RejectRole)): box.addButton(t, r)
        self._check(box)
    def test_plain_dialog_with_form_widgets(self):
        from PySide6 import QtWidgets
        from artitrade_pc.ui import theme as T
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([]); app.setStyleSheet(T.QSS)
        d = QtWidgets.QDialog(); l = QtWidgets.QVBoxLayout(d); l.addWidget(QtWidgets.QLabel("전략 운영 · 체크 = 운영 중")); l.addWidget(QtWidgets.QCheckBox("스와핑")); l.addWidget(QtWidgets.QRadioButton("전량 (100%)")); l.addWidget(QtWidgets.QLineEdit("")); l.addWidget(QtWidgets.QPushButton("닫기"))
        self._check(d)
if __name__ == "__main__": unittest.main()
