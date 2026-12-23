"""Colours, fonts and QSS. Tokens come from DESIGN.md."""

BG, PANEL, RAISED, LINE = "#15171B", "#1D2026", "#252932", "#30353F"
TEXT, MUTED = "#EDE8DF", "#9C968C"
ACCENT, ON_ACCENT = "#E6A23C", "#1B1305"
READY, ATTENTION, ERROR = "#86B57F", "#E0B15C", "#E0705F"
HOVER, PRESSED, FAINT = "#2D323C", "#1A1D22", "#676259"

UI_FONTS = ["Segoe UI"]
MONO_FONTS = ["Cascadia Mono", "Consolas", "Segoe UI"]
MONO_CSS = '"Cascadia Mono", "Consolas", "Segoe UI"'

QSS = f"""
* {{ font-family: "Segoe UI"; font-size: 13px; color: {TEXT}; outline: 0; }}
QMainWindow, QWidget#page {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px 8px; font-size: 12px; }}

QFrame#header {{ background: {PANEL}; border: 0; border-bottom: 1px solid {LINE}; }}
QFrame#footer {{ background: {PANEL}; border: 0; border-top: 1px solid {LINE}; }}
QLabel#appname {{ font-size: 20px; font-weight: 600; }}
QLabel#path {{ font-family: {MONO_CSS}; font-size: 12px; color: {MUTED}; }}
QLabel#muted {{ color: {MUTED}; font-size: 12px; }}
QLabel#section {{ color: {MUTED}; font-size: 12px; }}
QLabel#h1 {{ font-size: 20px; font-weight: 600; }}
QLabel#body {{ color: {MUTED}; }}
QLabel#mono {{ font-family: {MONO_CSS}; font-size: 12px; }}
QLabel#monomuted {{ font-family: {MONO_CSS}; font-size: 12px; color: {MUTED}; }}
QLabel#bannertitle {{ font-weight: 600; }}
QLabel#bannertitle[tone="ready"] {{ color: {READY}; }}
QLabel#bannertitle[tone="attention"] {{ color: {ATTENTION}; }}
QLabel#bannertitle[tone="error"] {{ color: {ERROR}; }}
QLabel#dropveil {{ background: rgba(21, 23, 27, 246); border: 2px solid {ACCENT}; font-size: 20px; font-weight: 600; }}

QFrame#card, QFrame#banner {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#rule {{ background: {LINE}; border: 0; }}
QScrollArea#side {{ background: {PANEL}; border: 0; border-right: 0; border-left: 1px solid {LINE}; }}
QWidget#sidebody {{ background: {PANEL}; }}

QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 0 16px; min-height: 34px; }}
QPushButton:hover {{ background: {HOVER}; border-color: #3D4350; }}
QPushButton:pressed {{ background: {PRESSED}; }}
QPushButton:focus {{ border-color: {TEXT}; }}
QPushButton:disabled {{ background: {PANEL}; color: {FAINT}; border-color: {LINE}; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; border: 1px solid {ACCENT}; font-weight: 600; padding: 0 24px; }}
QPushButton#primary:hover {{ background: #F0B04D; border-color: #F0B04D; }}
QPushButton#primary:pressed {{ background: #CC8D2E; border-color: #CC8D2E; }}
QPushButton#primary:focus {{ border: 2px solid {TEXT}; }}
QPushButton#primary:disabled {{ background: {RAISED}; color: {MUTED}; border: 1px solid {LINE}; font-weight: 400; }}

QPushButton#mode {{ background: transparent; border: 1px solid transparent; padding: 0; min-height: 41px; }}
QPushButton#mode:hover {{ background: #22262D; }}
QPushButton#mode:pressed {{ background: {PRESSED}; }}
QPushButton#mode:checked {{ background: {RAISED}; border-color: {LINE}; }}
QPushButton#mode:focus {{ border-color: {TEXT}; }}
QLabel#modename {{ font-weight: 600; }}

QPushButton#segment {{ background: transparent; border: 1px solid transparent; padding: 0 12px; min-height: 26px; color: {MUTED}; }}
QPushButton#segment:hover {{ color: {TEXT}; background: {PANEL}; }}
QPushButton#segment:pressed {{ background: {PRESSED}; }}
QPushButton#segment:checked {{ background: {RAISED}; border-color: {LINE}; color: {TEXT}; }}
QPushButton#segment:focus {{ border-color: {TEXT}; }}

QLineEdit {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 0 8px; min-height: 30px;
  selection-background-color: #4A4334; selection-color: {TEXT}; placeholder-text-color: {MUTED}; }}
QLineEdit:hover {{ border-color: #3D4350; }}
QLineEdit:focus {{ border-color: {TEXT}; }}
QLineEdit:disabled {{ color: {FAINT}; placeholder-text-color: {FAINT}; background: {PANEL}; }}
QLineEdit#celledit {{ font-family: {MONO_CSS}; font-size: 12px; border-radius: 4px; min-height: 0; padding: 0 5px; }}

QFrame#stepper {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; }}
QFrame#stepper:hover {{ border-color: #3D4350; }}
QFrame#stepper[focused="true"] {{ border-color: {TEXT}; }}
QFrame#stepper:disabled {{ background: {PANEL}; }}
QFrame#stepper QSpinBox {{ background: transparent; border: 0; min-height: 28px; selection-background-color: #4A4334; selection-color: {TEXT}; }}
QFrame#stepper QSpinBox:disabled {{ color: {FAINT}; }}
QFrame#stepper QToolButton {{ background: transparent; border: 0; border-radius: 5px; color: {MUTED}; font-size: 15px; min-width: 26px; min-height: 28px; }}
QFrame#stepper QToolButton:hover {{ background: {HOVER}; color: {TEXT}; }}
QFrame#stepper QToolButton:pressed {{ background: {PRESSED}; }}
QFrame#stepper QToolButton:disabled {{ color: {FAINT}; }}

QTableView {{ background: {BG}; border: 1px solid {LINE}; border-radius: 10px; gridline-color: transparent; }}
QTableView QWidget#viewport {{ background: transparent; }}
QHeaderView {{ background: transparent; border: 0; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; font-size: 12px; border: 0; border-bottom: 1px solid {LINE}; padding: 0 12px; }}
QTableCornerButton::section {{ background: {PANEL}; border: 0; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3A404B; border-radius: 4px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: #4C5361; }}
QScrollBar::handle:vertical:pressed {{ background: #5A6272; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
