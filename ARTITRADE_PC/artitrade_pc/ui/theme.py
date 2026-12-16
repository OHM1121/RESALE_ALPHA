"""Colors and type of the phone (PremiumUi / ChartStyle). PC differences: Korean system font stack, 14-inch laptop sizing in pt."""
from PySide6 import QtGui
BG, SURFACE, SURFACE_HIGH, LINE = "#06080d", "#0d1118", "#151c27", "#222c3c"
TEXT, MUTED = "#f3f7fb", "#9fb0c4"
PROFIT, LOSS, WAIT = "#43dfaf", "#ff7b8f", "#f5c36c"
STOCK, COIN = "#7aa7ff", "#43dfaf"
UP, DOWN = "#3ee0b5", "#ff7785"
FONT_STACK = ["Malgun Gothic", "맑은 고딕", "Noto Sans CJK KR", "Noto Sans KR", "Apple SD Gothic Neo", "Segoe UI", "DejaVu Sans"]

def qc(hex_or_tuple, alpha=255):
    c = QtGui.QColor(hex_or_tuple) if isinstance(hex_or_tuple, str) else QtGui.QColor(*hex_or_tuple)
    c.setAlpha(alpha); return c

def tone(v, known=True):
    if not known or v != v: return MUTED
    return PROFIT if v > 0 else LOSS if v < 0 else TEXT

def app_font(pt=10.5, bold=False):
    f = QtGui.QFont(); f.setFamilies(FONT_STACK); f.setPointSizeF(pt); f.setBold(bold); return f

QSS = f"""
* {{ color: {TEXT}; }}
QMainWindow, QWidget#root, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; }}
QFrame#card {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #101621, stop:1 #0b0f16); border: 1px solid {LINE}; border-radius: 15px; }}
QFrame#nav {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0b0f17, stop:1 #070a0f); border-right: 1px solid #1b2433; }}
QPushButton#navbtn {{ text-align: left; padding: 8px 14px; border: 1px solid transparent; border-radius: 10px; color: {MUTED}; background: transparent; font-size: 10.5pt; }}
QPushButton#navbtn:hover {{ background: #141c29; color: {TEXT}; border-color: #243248; }}
QPushButton#navbtn[active="true"] {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #142b29, stop:1 #111b28); color: #ffffff; font-weight: bold; border: 1px solid #245c53; border-left: 3px solid {PROFIT}; }}
QPushButton.act {{ background: {SURFACE_HIGH}; border: 1px solid {LINE}; border-radius: 10px; padding: 6px 14px; }}
QLabel#muted {{ color: {MUTED}; }}
QTableWidget {{ background: {SURFACE}; gridline-color: #1a2230; border: 1px solid {LINE}; border-radius: 12px; }}
QHeaderView::section {{ background: {SURFACE_HIGH}; color: {MUTED}; border: none; border-bottom: 1px solid {LINE}; padding: 7px; font-weight: bold; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #263144; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #3b4c68; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}

/* dialogs and form widgets: refined dark surface + hover glow */
QDialog, QMessageBox, QInputDialog {{ background: {SURFACE}; }}
QMessageBox QLabel, QDialog QLabel {{ color: {TEXT}; background: transparent; }}
QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #192231, stop:1 #121822); color: {TEXT}; border: 1px solid #283549; border-radius: 10px; padding: 6px 15px; min-height: 22px; }}
QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #222f43, stop:1 #18212f); border-color: #466185; color: #ffffff; }}
QPushButton:pressed {{ background: #0e141d; border-color: {PROFIT}; }}
QPushButton:disabled {{ color: #5b6778; background: #0d1016; border-color: #19202b; }}
QPushButton:default {{ border-color: {PROFIT}; }}
QDialogButtonBox QPushButton {{ min-width: 84px; }}
QMessageBox QLabel {{ min-width: 460px; }}
QMessageBox QPushButton {{ min-width: 150px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{ background: #090c12; color: {TEXT}; border: 1px solid {LINE}; border-radius: 9px; padding: 5px 10px; selection-background-color: #244866; }}
QLineEdit:focus, QComboBox:focus {{ border-color: #4a78a8; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; color: {TEXT}; selection-background-color: #1b283b; border: 1px solid {LINE}; }}
QCheckBox, QRadioButton {{ color: {TEXT}; background: transparent; spacing: 8px; }}
QMenu {{ background: #0f151f; color: {TEXT}; border: 1px solid #283549; border-radius: 10px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 7px; }} QMenu::item:selected {{ background: #1c2a3e; }}
QToolTip {{ background: #141c28; color: {TEXT}; border: 1px solid #30415a; border-radius: 8px; padding: 5px 9px; }}
QProgressBar {{ background: #0a0e15; border: 1px solid {LINE}; border-radius: 7px; text-align: center; color: {TEXT}; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2cb890, stop:1 #4ef0c0); border-radius: 6px; }}
QTabWidget::pane {{ border: 1px solid {LINE}; }} QTabBar::tab {{ background: {SURFACE}; color: {MUTED}; padding: 6px 14px; }} QTabBar::tab:selected {{ color: {TEXT}; background: {SURFACE_HIGH}; }}
"""
