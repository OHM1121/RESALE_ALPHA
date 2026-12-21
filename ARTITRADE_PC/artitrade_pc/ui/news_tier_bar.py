"""0.3.33: the 뉴스매매 tier filter strip (전체 / 뉴스매매 전체 / 데일리 / 주간 / 월간) shared by the four screens. Shown only while the engine delivers a news ledger."""
from PySide6 import QtCore, QtWidgets
from . import theme as T
from .. import news_view as NV, paths

ACCENT = "#f5c36c"


class TierFilterBar(QtWidgets.QWidget):
    changed = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = "all"; self._btns = {}
        lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(4, 0, 4, 0); lay.setSpacing(6)
        cap = QtWidgets.QLabel("뉴스매매 계층"); cap.setStyleSheet(f"color:{T.MUTED};font-size:11px;"); lay.addWidget(cap)
        for key, text in NV.FILTERS:
            b = QtWidgets.QPushButton(text); b.setCursor(QtCore.Qt.PointingHandCursor); b.setFixedHeight(26); b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.set_value(k)); self._btns[key] = b; lay.addWidget(b)
        lay.addStretch(1)
        self.info = QtWidgets.QLabel(""); self.info.setStyleSheet(f"color:{T.MUTED};font-size:11px;"); lay.addWidget(self.info)
        self.read_btn = QtWidgets.QPushButton("지시서 지금 읽기"); self.read_btn.setCursor(QtCore.Qt.PointingHandCursor); self.read_btn.setFixedHeight(26)
        self.read_btn.setStyleSheet(f"QPushButton{{color:#080c12;background:{ACCENT};border:1px solid {ACCENT};border-radius:12px;padding:0 14px;font-weight:bold;font-size:11px;}}QPushButton:disabled{{background:#0c1016;color:{T.MUTED};border-color:{T.LINE};}}")
        self.read_btn.clicked.connect(lambda _=False: self.request_read()); lay.addWidget(self.read_btn)
        self._style(); self.setVisible(False)

    def request_read(self):
        """Ask the engine for one directive read now: it consumes this file within about a second (news_runner_v0333.RESCAN_REQUEST)."""
        try:
            f = paths.ledger_dir() / "stock" / "news" / "rescan.request"
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text("", encoding="utf-8")
        except OSError as exc:
            self.info.setText(f"읽기 요청 실패: {type(exc).__name__}"); return False
        self.info.setText("읽기 요청함"); self.read_btn.setEnabled(False)
        QtCore.QTimer.singleShot(5000, self, lambda: self.read_btn.setEnabled(True))
        return True

    def _style(self):
        for k, b in self._btns.items():
            on = k == self.value; b.setChecked(on)
            b.setStyleSheet(f"QPushButton{{color:{'#080c12' if on else '#b0bed0'};background:{ACCENT if on else '#0c1016'};border:1px solid {ACCENT if on else T.LINE};border-radius:12px;padding:0 12px;font-weight:bold;font-size:11px;}}")

    def set_value(self, key, emit=True):
        if key not in self._btns or key == self.value: return
        self.value = key; self._style()
        if emit: self.changed.emit(key)

    def set_present(self, present, info=""):
        """Hide the strip (and fall back to 전체) when there is no news ledger, so a filter can never hide everything silently."""
        if not present and self.value != "all": self.set_value("all", emit=False)
        if info and self.read_btn.isEnabled(): self.info.setText(info)
        self.setVisible(bool(present))
