"""Folha de estilo (Qt StyleSheet) gerada a partir da paleta escolhida nas configurações."""
from __future__ import annotations

from typing import Dict


def stylesheet(c: Dict[str, str]) -> str:
    return f"""
* {{ font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 13px; color: {c['text']}; }}
QMainWindow, QDialog, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['background']}; }}
QFrame#sidebar {{ background: {c['sidebar']}; }}
QFrame#sidebar QLabel {{ color: #F3E8DD; }}
QLabel#brand {{ font-size: 18px; font-weight: 700; color: #FFFFFF; padding: 4px 6px 14px 6px; }}
QPushButton#nav {{ background: transparent; color: #E9DCCF; text-align: left; padding: 10px 12px; border: none; border-radius: 8px; }}
QPushButton#nav:hover {{ background: {c['sidebar_active']}; }}
QPushButton#nav:checked {{ background: {c['sidebar_active']}; color: #FFFFFF; font-weight: 600; }}
QLabel#title {{ font-size: 22px; font-weight: 700; }}
QLabel#subtitle, QLabel#muted {{ color: {c['muted']}; }}
QLabel#kpi {{ font-size: 20px; font-weight: 700; }}
QFrame#card {{ background: #FFFFFF; border: 1px solid {c['border']}; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; }}
QPushButton {{ background: #FFFFFF; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton#primary {{ background: {c['accent']}; color: #FFFFFF; border: 1px solid {c['accent']}; font-weight: 600; }}
QPushButton#primary:hover {{ border-color: {c['text']}; }}
QPushButton#danger {{ color: #A12B2B; }}
QLineEdit, QDateEdit, QComboBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: #FFFFFF; border: 1px solid {c['border']}; border-radius: 6px; padding: 5px 8px; }}
QLineEdit:focus, QDateEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent']}; }}
QLineEdit[state="invalid"] {{ border-color: #C0392B; background: #FDF1EF; }}
QLineEdit[state="warn"] {{ border-color: #D08A1E; background: #FFF7E8; }}
QListWidget {{ background: #FFFFFF; border: 1px solid {c['border']}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QTableWidget {{ background: #FFFFFF; border: 1px solid {c['border']}; border-radius: 8px; gridline-color: {c['border']};
    alternate-background-color: {c['background']}; selection-background-color: {c['accent_soft']}; selection-color: {c['text']}; }}
QHeaderView::section {{ background: {c['accent_soft']}; border: none; border-bottom: 1px solid {c['border']}; padding: 6px; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; border-bottom: 2px solid transparent; color: {c['muted']}; }}
QTabBar::tab:selected {{ color: {c['accent']}; border-bottom: 2px solid {c['accent']}; font-weight: 600; }}
QGroupBox {{ border: 1px solid {c['border']}; border-radius: 8px; margin-top: 12px; padding-top: 10px; background: #FFFFFF; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; font-weight: 600; color: {c['accent']}; }}
QMenu {{ background: #FFFFFF; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ padding: 5px 18px; color: {c['text']}; }}
QMenu::item:selected {{ background: {c['accent_soft']}; color: {c['text']}; }}
QCalendarWidget {{ background: #FFFFFF; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {c['accent']}; }}
QCalendarWidget QToolButton {{ color: #FFFFFF; background: transparent; border: none; padding: 4px 8px; font-weight: 600; }}
QCalendarWidget QToolButton:hover {{ background: {c['sidebar_active']}; }}
QCalendarWidget QSpinBox {{ background: #FFFFFF; color: {c['text']}; border: 1px solid {c['border']}; }}
QCalendarWidget QAbstractItemView:enabled {{ background: #FFFFFF; color: {c['text']};
    selection-background-color: {c['accent']}; selection-color: #FFFFFF; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {c['previous']}; }}
"""
