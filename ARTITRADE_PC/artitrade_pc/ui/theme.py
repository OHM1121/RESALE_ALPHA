"""Colors and type of the phone (PremiumUi / ChartStyle). PC differences: Korean system font stack, 14-inch laptop sizing in pt."""
from PySide6 import QtGui
BG, SURFACE, SURFACE_HIGH, LINE = "#000000", "#0c0e12", "#14171d", "#282d36"
TEXT, MUTED = "#f3f7fb", "#b1bcca"
PROFIT, LOSS, WAIT = "#43dfaf", "#ff7b8f", "#f5c36c"
STOCK, COIN = "#82a5ff", "#3fdeb0"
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
QFrame#card {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 14px; }}
QFrame#nav {{ background: #07090c; border-right: 1px solid {LINE}; }}
QPushButton#navbtn {{ text-align: left; padding: 9px 14px; border: none; border-radius: 10px; color: {MUTED}; background: transparent; font-size: 11pt; }}
QPushButton#navbtn:hover {{ background: {SURFACE_HIGH}; }}
QPushButton#navbtn[active="true"] {{ background: #1a2230; color: {TEXT}; font-weight: bold; }}
QPushButton.act {{ background: {SURFACE_HIGH}; border: 1px solid {LINE}; border-radius: 9px; padding: 6px 14px; }}
QLabel#muted {{ color: {MUTED}; }}
QTableWidget {{ background: {SURFACE}; gridline-color: {LINE}; border: 1px solid {LINE}; border-radius: 10px; }}
QHeaderView::section {{ background: {SURFACE_HIGH}; color: {MUTED}; border: none; border-bottom: 1px solid {LINE}; padding: 6px; }}
QScrollBar:vertical {{ background: {BG}; width: 10px; }} QScrollBar::handle:vertical {{ background: #2a3140; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}

/* dialogs and form widgets: dark surface, readable text (a light system dialog with white text was unreadable) */
QDialog, QMessageBox, QInputDialog {{ background: {SURFACE}; }}
QMessageBox QLabel, QDialog QLabel {{ color: {TEXT}; background: transparent; }}
QPushButton {{ background: {SURFACE_HIGH}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 9px; padding: 6px 16px; min-height: 22px; }}
QPushButton:hover {{ background: #1f2632; border-color: #3a4558; }}
QPushButton:pressed {{ background: #2a3342; }}
QPushButton:disabled {{ color: #6b7686; background: #0f1217; }}
QPushButton:default {{ border-color: {PROFIT}; }}
QDialogButtonBox QPushButton {{ min-width: 84px; }}
QMessageBox QLabel {{ min-width: 460px; }}
QMessageBox QPushButton {{ min-width: 150px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{ background: #0a0c10; color: {TEXT}; border: 1px solid {LINE}; border-radius: 8px; padding: 5px 8px; selection-background-color: #2a4a66; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; color: {TEXT}; selection-background-color: #1a2230; border: 1px solid {LINE}; }}
QCheckBox, QRadioButton {{ color: {TEXT}; background: transparent; spacing: 8px; }}
QMenu {{ background: {SURFACE}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 6px; }} QMenu::item:selected {{ background: #1a2230; }}
QToolTip {{ background: {SURFACE_HIGH}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px 8px; }}
QProgressBar {{ background: #0a0c10; border: 1px solid {LINE}; border-radius: 6px; text-align: center; color: {TEXT}; }}
QProgressBar::chunk {{ background: {PROFIT}; border-radius: 5px; }}
QTabWidget::pane {{ border: 1px solid {LINE}; }} QTabBar::tab {{ background: {SURFACE}; color: {MUTED}; padding: 6px 14px; }} QTabBar::tab:selected {{ color: {TEXT}; background: {SURFACE_HIGH}; }}
"""
