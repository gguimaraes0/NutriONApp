"""Janela principal e ponto de entrada do programa."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import settings as settings_mod
from ..db import Repository, connect
from .pages import PatientsPage, SettingsPage
from .theme import stylesheet


class MainWindow(QMainWindow):
    def __init__(self, repo: Repository, settings, conn):
        super().__init__()
        self.settings = settings
        self.setWindowTitle("NutriON - Avaliação antropométrica")
        self.resize(1280, 800)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(200)
        sl = QVBoxLayout(side)
        brand = QLabel("NutriON"); brand.setObjectName("brand"); sl.addWidget(brand)
        self.stack = QStackedWidget()
        self.patients = PatientsPage(repo, lambda: self.settings)
        self.config = SettingsPage(settings, conn)
        self.config.applied.connect(self.apply_theme)
        group = QButtonGroup(self)
        for i, (text, page) in enumerate((("Pacientes", self.patients), ("Configurações", self.config))):
            b = QPushButton(text); b.setObjectName("nav"); b.setCheckable(True); b.setChecked(i == 0)
            group.addButton(b, i); sl.addWidget(b); self.stack.addWidget(page)
        group.setExclusive(True)
        group.idClicked.connect(self.stack.setCurrentIndex)
        sl.addStretch(1)
        root = QWidget(); rl = QHBoxLayout(root); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)
        rl.addWidget(side)
        body = QWidget(); bl = QVBoxLayout(body); bl.setContentsMargins(20, 16, 20, 16); bl.addWidget(self.stack)
        rl.addWidget(body, 1)
        self.setCentralWidget(root)
        self.apply_theme()

    def apply_theme(self):
        QApplication.instance().setStyleSheet(stylesheet(self.settings.colors()))


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("NutriON")
    icon = Path(__file__).parent / "assets" / "icon.png"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    settings = settings_mod.load()
    try:
        conn = connect(settings_mod.app_dir() / "antropo.db")
    except Exception as e:
        QMessageBox.critical(None, "NutriON", f"Não foi possível abrir o banco de dados:\n{e}")
        return 1
    win = MainWindow(Repository(conn), settings, conn)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
