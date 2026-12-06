"""Janela principal e ponto de entrada do programa."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import __version__, services, settings as settings_mod
from ..errorlog import log_exception
from ..db import Repository, connect
from . import dialogs
from .pages import PatientsPage, SettingsPage
from .theme import stylesheet


ASSETS = (Path(__file__).parent / "assets").as_posix()      # ícones do tema (check, setas)


class MainWindow(QMainWindow):
    def __init__(self, repo: Repository, settings, conn):
        super().__init__()
        self.settings, self.conn = settings, conn
        self.setWindowTitle("NutriHR - Avaliação antropométrica")
        # cabe em notebooks pequenos: nunca maior que a área útil da tela (sem passar por baixo da barra de tarefas)
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        w, h = (min(1280, int(area.width() * 0.96)), min(800, int(area.height() * 0.94))) if area else (1280, 800)
        self.setMinimumSize(880, 520)
        self.resize(w, h)
        if area:
            self.move(area.x() + (area.width() - w) // 2, area.y() + (area.height() - h) // 2)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(168)
        sl = QVBoxLayout(side)
        brand = QLabel("NutriHR"); brand.setObjectName("brand"); sl.addWidget(brand)
        self.stack = QStackedWidget()
        self.patients = PatientsPage(repo, lambda: self.settings)
        self.config = SettingsPage(settings, conn)
        self.config.applied.connect(self.apply_theme)
        self.config.restored.connect(self.after_restore)
        group = QButtonGroup(self)
        for i, (text, page) in enumerate((("Pacientes", self.patients), ("Configurações", self.config))):
            b = QPushButton(text); b.setObjectName("nav"); b.setCheckable(True); b.setChecked(i == 0)
            group.addButton(b, i); sl.addWidget(b); self.stack.addWidget(page)
        group.setExclusive(True)
        group.idClicked.connect(self.stack.setCurrentIndex)
        sl.addStretch(1)
        ver = QLabel(f"Versão {__version__}"); ver.setStyleSheet("color:#A89587; font-size:11px;")
        sl.addWidget(ver)
        root = QWidget(); rl = QHBoxLayout(root); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(0)
        rl.addWidget(side)
        body = QWidget(); bl = QVBoxLayout(body); bl.setContentsMargins(20, 16, 20, 16); bl.addWidget(self.stack)
        rl.addWidget(body, 1)
        self.setCentralWidget(root)
        self.apply_theme()

    def closeEvent(self, event):
        if self.settings.auto_backup:                     # nunca impede o programa de fechar
            services.auto_backup(self.conn, self.settings.resolved_backup_dir(), self.settings.backup_keep)
        super().closeEvent(event)

    def after_restore(self):
        view = self.patients.view
        view.patient = None
        self.patients.stack.setCurrentIndex(0)
        self.patients.refresh()

    def apply_theme(self):
        dialogs.set_calendar_text(self.settings.ui_colors()["text"])
        QApplication.instance().setStyleSheet(stylesheet(self.settings.ui_colors(), self.settings.font_size, ASSETS))
        self.patients.refresh(keep=True)               # refaz a lista e os gráficos com as novas cores
        view = self.patients.view
        if view.patient is not None:
            e = view.current_entry()
            view.load(view.patient.id, e.assessment.id if e else None)


_in_hook = False


def install_excepthook() -> None:
    """Erro inesperado: grava no log e mostra uma janela em português em vez de fechar em silêncio."""
    def hook(t, e, tb):
        global _in_hook
        if issubclass(t, KeyboardInterrupt) or _in_hook:
            sys.__excepthook__(t, e, tb)
            return
        _in_hook = True
        try:
            log = settings_mod.app_dir() / "nutrihr.log"
            log_exception(log, t, e, tb, __version__)
            QMessageBox.critical(None, "NutriHR", "Ocorreu um erro inesperado, mas seus dados estão salvos.\n\n"
                                 f"Se acontecer de novo, envie este arquivo para o suporte:\n{log}")
        except Exception:
            pass
        finally:
            _in_hook = False
    sys.excepthook = hook


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")                  # aparência igual em qualquer Windows e boa base para o tema
    app.setApplicationName("NutriHR")
    install_excepthook()
    icon = Path(__file__).parent / "assets" / "icon.png"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    settings = settings_mod.load()
    try:
        conn = connect(settings_mod.app_dir() / "antropo.db")
    except Exception as e:
        QMessageBox.critical(None, "NutriHR", f"Não foi possível abrir o banco de dados:\n{e}")
        return 1
    repo = Repository(conn)
    try:
        repo.purge_trash_older_than(60)               # esvazia da lixeira o que passou de 60 dias
    except Exception:
        pass
    win = MainWindow(repo, settings, conn)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
