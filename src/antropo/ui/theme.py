"""Folha de estilo (Qt StyleSheet) gerada a partir da paleta escolhida nas configurações."""
from __future__ import annotations

from typing import Dict


def stylesheet(c: Dict[str, str], font_px: int = 13, assets: str = "") -> str:
    """`assets` = pasta dos ícones (check/down/up). Sem ela, as setas e o "v" ficam no desenho padrão."""
    def img(name: str) -> str:
        return f"image: url({assets}/{name}.png);" if assets else ""
    return f"""
* {{ font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: {font_px}px; color: {c['text']}; }}
QMainWindow, QDialog, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['background']}; }}
QFrame#sidebar {{ background: {c['sidebar']}; }}
QFrame#sidebar QLabel {{ color: #F3E8DD; }}
QLabel#brand {{ font-size: {font_px + 5}px; font-weight: 700; color: #FFFFFF; padding: 4px 6px 14px 6px; }}
QPushButton#nav {{ background: transparent; color: #E9DCCF; text-align: left; padding: 10px 12px; border: none; border-radius: 8px; }}
QPushButton#nav:hover {{ background: {c['sidebar_active']}; }}
QPushButton#nav:checked {{ background: {c['sidebar_active']}; color: #FFFFFF; font-weight: 600; border-left: 3px solid #F3E8DD; }}
QLabel#title {{ font-size: {font_px + 9}px; font-weight: 700; }}
QLabel#subtitle, QLabel#muted {{ color: {c['muted']}; }}
QLabel#kpi {{ font-size: {font_px + 7}px; font-weight: 700; }}
QFrame#card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; }}
QPushButton {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton#primary {{ background: {c['accent']}; color: #FFFFFF; border: 1px solid {c['accent']}; font-weight: 600; }}
QPushButton#primary:hover {{ border-color: {c['text']}; }}
QPushButton#danger {{ color: #A12B2B; }}
QLineEdit, QDateEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 5px 8px; }}
QLineEdit:focus, QDateEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent_text']}; }}
QLineEdit[state="invalid"] {{ border-color: #C0392B; background: #FDF1EF; color: #2A1D16; }}
QLineEdit[state="warn"] {{ border-color: #D08A1E; background: #FFF7E8; color: #2A1D16; }}
QListWidget {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QTableWidget {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; gridline-color: {c['border']};
    alternate-background-color: {c['background']}; selection-background-color: {c['accent_soft']}; selection-color: {c['text']}; }}
QHeaderView::section {{ background: {c['accent_soft']}; border: none; border-bottom: 1px solid {c['border']}; padding: 6px; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; border-bottom: 2px solid transparent; color: {c['muted']}; }}
QTabBar::tab:selected {{ color: {c['accent_text']}; border-bottom: 2px solid {c['accent']}; font-weight: 600; }}
QGroupBox {{ border: 1px solid {c['border']}; border-radius: 8px; margin-top: 12px; padding-top: 10px; background: {c['surface']}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; font-weight: 600; color: {c['accent_text']}; }}
QMenu {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ padding: 5px 18px; color: {c['text']}; }}
QMenu::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QCalendarWidget {{ background: {c['surface']}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {c['accent']}; }}
QCalendarWidget QToolButton {{ color: #FFFFFF; background: transparent; border: none; padding: 4px 8px; font-weight: 600; }}
QCalendarWidget QToolButton:hover {{ background: {c['sidebar_active']}; }}
QCalendarWidget QSpinBox {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; }}
QCalendarWidget QAbstractItemView:enabled {{ background: {c['surface']}; color: {c['text']};
    selection-background-color: {c['accent']}; selection-color: #FFFFFF; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {c['muted']}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QTableView::indicator, QListView::indicator {{
    width: 18px; height: 18px; border: 2px solid {c['muted']}; border-radius: 5px; background: {c['surface']}; }}
QCheckBox::indicator:hover, QTableView::indicator:hover {{ border-color: {c['accent_text']}; }}
QCheckBox::indicator:checked, QTableView::indicator:checked, QListView::indicator:checked {{
    background: {c['accent']}; border-color: {c['accent']}; {img('check')} }}
QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox {{ min-height: 22px; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ {img('down')} width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']};
    selection-background-color: {c['accent_soft']}; selection-color: {c['text']}; outline: 0; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 24px; border: none; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 24px; border: none; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ {img('up')} width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ {img('down')} width: 10px; height: 10px; }}
QPushButton:disabled {{ color: {c['muted']}; background: {c['background']}; border-color: {c['border']}; }}
QPushButton#primary:disabled {{ background: {c['border']}; border-color: {c['border']}; color: {c['muted']}; }}
QPushButton:focus {{ border-color: {c['accent_text']}; }}
QTableWidget::item {{ padding: 4px 8px; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['previous']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['previous']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: transparent; width: 10px; }}
QScrollArea {{ border: none; }}
"""
