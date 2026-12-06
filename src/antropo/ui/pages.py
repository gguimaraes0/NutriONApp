"""Páginas principais: pacientes (lista + histórico + longitudinal) e configurações."""
from __future__ import annotations

import re
import html
import sqlite3
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .. import services, settings as settings_mod
from ..calc import EQUATIONS, LABELS
from ..db import Patient, Repository
from ..report import export_longitudinal, export_patient_report, export_report
from ..report.pdf import fmt, fmt_date
from ..settings import PALETTES, Settings
from .. import __version__
from ..errorlog import log_exception  # noqa: F401  (usado pelo app.py)
from ..importer import merge_workbooks, read_workbook, read_workbooks
from ..viewmodels import chart_series, comparison_table, longitudinal_table, patient_subtitle
from .dialogs import AssessmentDialog, ImportDialog, PatientDialog, TrashDialog
from ..exporter import export_csv, export_xlsx
from ..report.pdf import safe_filename


def open_file(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def make_table(headers: List[str], rows: List[List[str]], numeric_from: int = 1) -> QTableWidget:
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            it = QTableWidgetItem(text)
            if c >= numeric_from:
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(r, c, it)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
    for c in range(1, len(headers)):
        t.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
    t.verticalHeader().setDefaultSectionSize(max(28, int(t.fontMetrics().height() * 2)))
    return t


def card() -> QFrame:
    f = QFrame(); f.setObjectName("card")
    return f


class KpiCard(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        t = QLabel(title); t.setObjectName("muted")
        self.value = QLabel("-"); self.value.setObjectName("kpi")
        self.sub = QLabel(""); self.sub.setObjectName("muted")
        for w in (t, self.value, self.sub):
            lay.addWidget(w)

    def set(self, value: str, sub: str = ""):
        self.value.setText(value); self.sub.setText(sub)


class LineChart(QWidget):
    """Gráfico de linha simples desenhado com QPainter (sem bibliotecas extras)."""

    def __init__(self, title, labels, values, nd, colors):
        super().__init__()
        self.title, self.labels, self.values, self.nd, self.c = title, labels, values, nd, colors
        self.setMinimumHeight(210)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(self.c["border"]), 1))
        p.setBrush(QColor(self.c["surface"]))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 10, 10)
        p.setPen(QColor(self.c["text"]))
        f = QFont(); f.setBold(True); f.setPointSize(10); p.setFont(f)
        p.drawText(14, 22, self.title)
        small = QFont(); small.setPointSize(8); p.setFont(small)
        x0, x1, y0, y1 = 50.0, w - 18.0, h - 30.0, 40.0          # y0 = base, y1 = topo
        vals = [v for v in self.values if v is not None]
        if not vals:
            p.setPen(QColor(self.c["muted"])); p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, "sem dados")
            return
        lo, hi = min(vals), max(vals)
        pad = (hi - lo) * 0.2 if hi > lo else max(abs(hi) * 0.05, 0.5)
        lo, hi = lo - pad, hi + pad
        n = len(self.values)
        xs = [x0 + (i + 0.5) * (x1 - x0) / n for i in range(n)]
        Y = lambda v: y0 - (v - lo) / (hi - lo) * (y0 - y1)
        for g in (lo + pad, (lo + hi) / 2, hi - pad):             # linhas de grade
            p.setPen(QPen(QColor(self.c["border"]), 1))
            p.drawLine(QPointF(x0, Y(g)), QPointF(x1, Y(g)))
            p.setPen(QColor(self.c["muted"]))
            p.drawText(QRectF(0, Y(g) - 8, x0 - 6, 16), Qt.AlignRight | Qt.AlignVCenter, fmt(g, self.nd))
        accent = QColor(self.c["accent"])
        p.setPen(QPen(accent, 2))
        for i in range(n - 1):
            if self.values[i] is not None and self.values[i + 1] is not None:
                p.drawLine(QPointF(xs[i], Y(self.values[i])), QPointF(xs[i + 1], Y(self.values[i + 1])))
        step = 1 if n <= 8 else 2 if n <= 16 else 3
        for i, v in enumerate(self.values):
            if v is not None:
                p.setPen(QPen(QColor(self.c["surface"]), 1.5)); p.setBrush(accent)
                p.drawEllipse(QPointF(xs[i], Y(v)), 4, 4)
                if n <= 8:
                    p.setPen(QColor(self.c["text"]))
                    p.drawText(QRectF(xs[i] - 30, Y(v) - 22, 60, 16), Qt.AlignCenter, fmt(v, self.nd))
            if i % step == 0 or i == n - 1:
                p.setPen(QColor(self.c["muted"]))
                p.drawText(QRectF(xs[i] - 30, y0 + 6, 60, 16), Qt.AlignCenter, self.labels[i])


# ------------------------------------------------------------------ paciente
class PatientView(QWidget):
    changed = Signal()          # algo foi salvo/excluído: a lista precisa atualizar
    deleted = Signal()          # paciente excluído: voltar à tela vazia

    def __init__(self, repo: Repository, get_settings: Callable[[], Settings]):
        super().__init__()
        self.repo, self.get_settings = repo, get_settings
        self.patient: Optional[Patient] = None
        self.entries: List[services.HistoryEntry] = []

        self.title = QLabel(); self.title.setObjectName("title")
        self.subtitle = QLabel(); self.subtitle.setObjectName("subtitle")
        self.btn_new = QPushButton("+ Nova avaliação"); self.btn_new.setObjectName("primary")
        self.btn_new.clicked.connect(self.new_assessment)
        # ações secundárias ficam num menu "Mais": o cabeçalho cabe em telas pequenas
        self.btn_more = QPushButton("Mais")
        more = QMenu(self.btn_more)
        more.addAction("Editar paciente", self.edit_patient)
        self.btn_archive = more.addAction("Arquivar", self.toggle_archive)
        more.addAction("Importar mais avaliações (planilhas)…", self.import_more)
        more.addAction("Exportar dados…", self.export_patient)
        more.addAction("Lixeira de avaliações", self.open_trash)
        more.addSeparator()
        more.addAction("Excluir paciente…", self.delete_patient)
        self.btn_more.setMenu(more)
        head = QHBoxLayout()
        left = QVBoxLayout(); left.addWidget(self.title); left.addWidget(self.subtitle)
        head.addLayout(left, 1)
        head.addWidget(self.btn_more); head.addWidget(self.btn_new)

        # ---- aba Avaliações
        self.av_list = QListWidget(); self.av_list.setFixedWidth(176)
        self.av_list.currentRowChanged.connect(self.show_assessment)
        self.compare = QComboBox(); self.compare.currentIndexChanged.connect(self.refresh_dashboard)
        self.kpis = [KpiCard(t) for t in ("Massa corporal", "% de gordura", "Massa muscular", "Cintura")]
        kp = QHBoxLayout()
        for k in self.kpis:
            kp.addWidget(k)
        self.table_holder = QVBoxLayout()
        self.btn_pdf = QPushButton("Gerar relatório"); self.btn_pdf.setObjectName("primary")
        menu = QMenu(self.btn_pdf)
        menu.addAction("Relatório técnico (para o profissional)", lambda: self.make_pdf("tecnico"))
        menu.addAction("Relatório do paciente (simples e visual)", lambda: self.make_pdf("paciente"))
        menu.addSeparator()
        menu.addAction("Os dois (técnico e paciente)", lambda: self.make_pdf("ambos"))
        self.btn_pdf.setMenu(menu)
        self.btn_edit_av = QPushButton("Editar avaliação")
        self.btn_del_av = QPushButton("Excluir"); self.btn_del_av.setObjectName("danger")
        self.btn_edit_av.clicked.connect(self.edit_assessment)
        self.btn_del_av.clicked.connect(self.delete_assessment)
        bar = QHBoxLayout()                               # linha 1: com o que comparar
        lab = QLabel("Comparar com:"); lab.setObjectName("muted")
        bar.addWidget(lab); bar.addWidget(self.compare, 1)
        actions = QHBoxLayout()                           # linha 2: ações da avaliação (não estouram em telas estreitas)
        actions.addStretch(1)
        actions.addWidget(self.btn_edit_av); actions.addWidget(self.btn_del_av); actions.addWidget(self.btn_pdf)
        from PySide6.QtWidgets import QSizePolicy
        self.compare.setSizeAdjustPolicy(QComboBox.AdjustToContents); self.compare.setMinimumWidth(190)
        for b in (self.btn_edit_av, self.btn_del_av, self.btn_pdf, self.btn_more, self.btn_new):
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)      # o texto do botão nunca é cortado
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 44)
        right = QVBoxLayout(); right.addLayout(bar); right.addLayout(actions); right.addLayout(kp); right.addLayout(self.table_holder, 1)
        self.dash = QWidget(); dl = QHBoxLayout(self.dash); dl.setContentsMargins(0, 8, 0, 0)
        dl.addWidget(self.av_list); dl.addLayout(right, 1)
        self.empty_av = QLabel("Nenhuma avaliação ainda.\nClique em “+ Nova avaliação” para começar.")
        self.empty_av.setAlignment(Qt.AlignCenter); self.empty_av.setObjectName("muted")
        self.av_stack = QStackedWidget(); self.av_stack.addWidget(self.empty_av); self.av_stack.addWidget(self.dash)

        # ---- aba Longitudinal
        self.chart_grid = QGridLayout()
        self.long_holder = QVBoxLayout()
        self.btn_long = QPushButton("Gerar relatório longitudinal (PDF)"); self.btn_long.setObjectName("primary")
        self.btn_long.clicked.connect(self.make_longitudinal)
        hint = QLabel("Marque as avaliações que entram no relatório. Ele é separado do relatório Anterior × Atual.")
        hint.setObjectName("muted")
        inner = QWidget(); ll = QVBoxLayout(inner)
        ll.addLayout(self.chart_grid); ll.addWidget(hint); ll.addLayout(self.long_holder)
        ll.addWidget(self.btn_long, 0, Qt.AlignRight)
        lw = QScrollArea(); lw.setWidgetResizable(True); lw.setWidget(inner); lw.setFrameShape(QFrame.NoFrame)
        self.long_table: Optional[QTableWidget] = None

        self.tabs = QTabWidget(); self.tabs.addTab(self.av_stack, "Avaliações"); self.tabs.addTab(lw, "Longitudinal")
        lay = QVBoxLayout(self); lay.addLayout(head); lay.addWidget(self.tabs, 1)

    # ---- dados
    def load(self, patient_id: int, select_assessment_id: Optional[int] = None):
        self.patient = self.repo.get_patient(patient_id)
        if self.patient is None:
            return
        p = self.patient
        self.title.setText(p.name + ("  (arquivado)" if p.archived else ""))
        self.subtitle.setText(patient_subtitle(p))
        self.btn_archive.setText("Desarquivar" if p.archived else "Arquivar")
        self.entries = services.history(self.repo, patient_id)
        self.av_list.blockSignals(True); self.av_list.clear()
        for e in reversed(self.entries):            # mais recente primeiro
            it = QListWidgetItem(f"Av.{e.number}   {fmt_date(e.assessment.date)}")
            it.setData(Qt.UserRole, e.assessment.id)
            self.av_list.addItem(it)
        self.av_list.blockSignals(False)
        self.av_stack.setCurrentIndex(1 if self.entries else 0)
        self.btn_long.setEnabled(bool(self.entries))
        self.fill_longitudinal()
        if self.entries:
            target = 0
            for row in range(self.av_list.count()):
                if self.av_list.item(row).data(Qt.UserRole) == select_assessment_id:
                    target = row
            self.av_list.setCurrentRow(target)
            self.show_assessment(target)

    def current_entry(self) -> Optional[services.HistoryEntry]:
        row = self.av_list.currentRow()
        return self.entries[len(self.entries) - 1 - row] if 0 <= row < len(self.entries) else None

    def show_assessment(self, _row: int):
        e = self.current_entry()
        if e is None:
            return
        self.compare.blockSignals(True); self.compare.clear()
        if e.number > 1:
            self.compare.addItem("Avaliação anterior", None)
            for o in self.entries:
                if o.number < e.number - 1:
                    self.compare.addItem(f"Av.{o.number}  {fmt_date(o.assessment.date)}", o.assessment.id)
        else:
            self.compare.addItem("Primeira avaliação (sem comparação)", None)
        self.compare.blockSignals(False)
        self.refresh_dashboard()

    def base_entry(self, e: services.HistoryEntry) -> Optional[services.HistoryEntry]:
        if e.number == 1:
            return None
        chosen = self.compare.currentData()
        if chosen is None:
            return self.entries[e.number - 2]
        return next(o for o in self.entries if o.assessment.id == chosen)

    def refresh_dashboard(self, *_):
        e = self.current_entry()
        if e is None:
            return
        prev = self.base_entry(e)
        r, pr = e.results, prev.results if prev else None
        specs = [(r.measures["mass"].final, pr.measures["mass"].final if pr else None, 1, False, " kg"),
                 (r.fat_pct, pr.fat_pct if pr else None, 1, True, ""),
                 (r.muscle_mass, pr.muscle_mass if pr else None, 1, False, " kg"),
                 (r.measures["waist"].final, pr.measures["waist"].final if pr else None, 0, False, " cm")]
        for k, (cur, old, nd, pct, unit) in zip(self.kpis, specs):
            sub = "" if old is None or cur is None else \
                f"anterior {fmt(old, nd, pct)}  ({'+' if cur - old > 0 else ''}{fmt(cur - old, nd, pct)})"
            k.set((fmt(cur, nd, pct) + (" %" if pct else unit)) if cur is not None else "-", sub)
        rows = [list(x) for x in comparison_table(r, pr)]
        while self.table_holder.count():
            w = self.table_holder.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.table_holder.addWidget(make_table(["", "Anterior", "Atual", "Dif."], [[a, b, c, d] for a, b, c, d in rows]))

    def fill_longitudinal(self):
        while self.long_holder.count():
            w = self.long_holder.takeAt(0).widget()
            if w:
                w.deleteLater()
        while self.chart_grid.count():
            w = self.chart_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not self.entries:
            return
        for i, (title, labels, values, nd) in enumerate(chart_series(self.entries)):
            self.chart_grid.addWidget(LineChart(title, labels, values, nd, self.get_settings().ui_colors()), i // 2, i % 2)
        headers, rows = longitudinal_table(self.entries)
        t = make_table(headers, rows, numeric_from=2)
        t.setMinimumHeight(min(60 + 30 * len(rows), 420))
        for r in range(t.rowCount()):                 # caixa de seleção na primeira coluna
            it = t.item(r, 0)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            it.setData(Qt.UserRole, self.entries[r].assessment.id)
        t.setSelectionMode(QAbstractItemView.NoSelection)
        self.long_table = t
        self.long_holder.addWidget(t)

    # ---- ações
    def new_assessment(self):
        s = self.get_settings()
        last = self.entries[-1].assessment if self.entries else None      # repete equação e meta da última avaliação
        d = AssessmentDialog(self.repo, self.patient, None, last.equation if last else s.default_equation,
                             last.target_fat_pct if last else s.default_target_fat_pct, self,
                             previous=last if s.prefill_stable else None)
        if d.exec():
            self.load(self.patient.id, d.assessment.id)
            self.changed.emit()

    def edit_assessment(self):
        e = self.current_entry()
        if e is None:
            return
        s = self.get_settings()
        d = AssessmentDialog(self.repo, self.patient, e.assessment, s.default_equation, s.default_target_fat_pct, self)
        if d.exec():
            self.load(self.patient.id, e.assessment.id)
            self.changed.emit()

    def delete_assessment(self):
        e = self.current_entry()
        if e and QMessageBox.question(
                self, "Excluir avaliação",
                f"Excluir a Av.{e.number} de {fmt_date(e.assessment.date)}? Ela vai para a Lixeira.") == QMessageBox.Yes:
            self.repo.delete_assessment(e.assessment.id)
            self.load(self.patient.id)
            self.changed.emit()
            QMessageBox.information(self, "Avaliação excluída", "A avaliação foi para a Lixeira "
                                    "(botão no alto da tela) e pode ser recuperada por 60 dias.")

    def edit_patient(self):
        if PatientDialog(self.repo, self.patient, self).exec():
            self.load(self.patient.id)
            self.changed.emit()

    def export_patient(self):
        base = self.get_settings().resolved_reports_dir() / safe_filename(self.patient.name)
        path, chosen = QFileDialog.getSaveFileName(self, "Exportar dados do paciente", str(base),
                                                   "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return
        try:
            out = export_csv(self.repo, path, self.patient.id) if "csv" in chosen.lower() or path.lower().endswith(".csv") \
                else export_xlsx(self.repo, path if path.lower().endswith(".xlsx") else path + ".xlsx", self.patient.id)
        except Exception as ex:
            QMessageBox.critical(self, "Exportar", f"Não foi possível exportar:\n{ex}")
            return
        self.offer_open(out)

    def open_trash(self):
        d = TrashDialog(self.repo, self.patient, self)
        d.exec()
        if d.changed:
            self.load(self.patient.id)
            self.changed.emit()

    def import_more(self):
        """Adiciona a este paciente as avaliações de uma ou mais planilhas (ex.: o 2º arquivo com Av.7 a Av.12)."""
        paths, _ = QFileDialog.getOpenFileNames(self, "Escolher planilhas deste paciente", str(Path.home()),
                                                "Planilhas Excel (*.xlsx *.xlsm)")
        if not paths:
            return
        wbs, errors = [], []
        for path in paths:
            try:
                wbs.append((read_workbook(path), Path(path).stem))
            except Exception as ex:
                errors.append(f"{Path(path).name}: {ex}")
        if errors:
            QMessageBox.warning(self, "Importar planilhas", "Não consegui ler:\n" + "\n".join(errors))
        if not wbs:
            return
        wb = merge_workbooks([w for w, _ in wbs], [n for _, n in wbs])
        if not wb.assessments:
            QMessageBox.information(self, "Importar planilhas", "As planilhas não têm medidas preenchidas.")
            return
        s = self.get_settings()
        dlg = ImportDialog(self.repo, self.patient, wb, s.default_equation, s.default_target_fat_pct, self)
        dlg.exec()
        if dlg.imported:
            self.changed.emit()
            self.load(self.patient.id)

    def delete_patient(self):
        n = len(self.repo.list_assessments(self.patient.id))
        if QMessageBox.question(
                self, "Excluir paciente",
                f"Excluir definitivamente {self.patient.name} e {n} avaliação(ões)?\n\n"
                "Esta ação não pode ser desfeita. Se só quiser tirar da lista, use Arquivar.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.repo.delete_patient(self.patient.id)
        self.deleted.emit()

    def toggle_archive(self):
        self.patient.archived = not self.patient.archived
        self.repo.update_patient(self.patient)
        self.load(self.patient.id)
        self.changed.emit()

    def make_pdf(self, kind: str = "tecnico"):
        e = self.current_entry()
        if e is None:
            return
        prev = self.base_entry(e)
        fns = {"tecnico": [export_report], "paciente": [export_patient_report],
               "ambos": [export_report, export_patient_report]}[kind]
        try:
            paths = [fn(self.repo, self.get_settings(), e.assessment.id, prev.assessment.id if prev else None)
                     for fn in fns]
        except Exception as ex:                       # mostra o motivo em vez de fechar o programa
            QMessageBox.critical(self, "Não foi possível gerar o relatório", str(ex))
            return
        self.offer_open(paths)

    def make_longitudinal(self):
        ids = [self.long_table.item(r, 0).data(Qt.UserRole) for r in range(self.long_table.rowCount())
               if self.long_table.item(r, 0).checkState() == Qt.Checked]
        if not ids:
            QMessageBox.information(self, "Longitudinal", "Marque ao menos uma avaliação.")
            return
        try:
            path = export_longitudinal(self.repo, self.get_settings(), self.patient.id, ids)
        except Exception as ex:
            QMessageBox.critical(self, "Não foi possível gerar o relatório", str(ex))
            return
        self.offer_open(path)

    def offer_open(self, paths):
        paths = [paths] if isinstance(paths, Path) else list(paths)
        box = QMessageBox(self)
        box.setWindowTitle("Relatório gerado" if len(paths) == 1 else "Relatórios gerados")
        box.setText("Salvo em:\n" + "\n".join(str(p) for p in paths))
        open_btn = box.addButton("Abrir PDF" if len(paths) == 1 else "Abrir os PDFs", QMessageBox.AcceptRole)
        folder_btn = box.addButton("Abrir pasta", QMessageBox.ActionRole)
        box.addButton("Fechar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            for p in paths:
                open_file(p)
        elif box.clickedButton() is folder_btn:
            open_file(paths[0].parent)


class PatientsPage(QWidget):
    def __init__(self, repo: Repository, get_settings: Callable[[], Settings]):
        super().__init__()
        self.repo = repo
        self.search = QLineEdit(); self.search.setPlaceholderText("Buscar paciente…")
        self.archived = QCheckBox("Mostrar arquivados")
        self.list = QListWidget()
        new = QPushButton("+ Novo paciente"); new.setObjectName("primary")
        new.clicked.connect(self.new_patient)
        imp = QPushButton("Importar planilha…")
        imp.clicked.connect(self.import_workbook)
        self.get_settings = get_settings
        self.search.textChanged.connect(self.refresh)
        self.archived.toggled.connect(self.refresh)
        self.list.currentItemChanged.connect(self.select)
        side = QWidget(); sl = QVBoxLayout(side); sl.setContentsMargins(0, 0, 8, 0)
        for w in (self.search, self.archived, self.list, new, imp):
            sl.addWidget(w)
        side.setMinimumWidth(210); side.setMaximumWidth(340)
        self.view = PatientView(repo, get_settings)
        self.view.changed.connect(lambda: self.refresh(keep=True))
        self.view.deleted.connect(self.refresh)
        self.empty = QLabel("Selecione um paciente ou crie um novo.")
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setObjectName("muted")
        self.stack = QStackedWidget(); self.stack.addWidget(self.empty); self.stack.addWidget(self.view)
        split = QSplitter(); split.addWidget(side); split.addWidget(self.stack)
        split.setStretchFactor(1, 1); split.setChildrenCollapsible(False)
        lay = QVBoxLayout(self); lay.addWidget(split)
        self.refresh()

    def refresh(self, *_, keep: bool = False):
        current = self.list.currentItem().data(Qt.UserRole) if keep and self.list.currentItem() else None
        self.list.blockSignals(True); self.list.clear()
        for p in self.repo.list_patients(self.search.text(), self.archived.isChecked()):
            n = len(self.repo.list_assessments(p.id))
            it = QListWidgetItem()
            it.setData(Qt.UserRole, p.id)
            it.setSizeHint(QSize(0, 54))
            self.list.addItem(it)
            col = self.get_settings().ui_colors()
            label = QLabel(f"<b>{html.escape(p.name)}</b><br><span style='color:{col['muted']}; font-size:11px'>"
                           f"{'1 avaliação' if n == 1 else f'{n} avaliações'}"
                           f"{'  ·  arquivado' if p.archived else ''}</span>")
            label.setTextFormat(Qt.RichText)
            label.setStyleSheet("background: transparent; padding-left: 4px;")
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.list.setItemWidget(it, label)
            if p.id == current:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        if current is None or self.list.currentItem() is None:
            self.stack.setCurrentIndex(0)

    def select(self, item, _prev=None):
        if item is None:
            self.stack.setCurrentIndex(0)
            return
        self.view.load(item.data(Qt.UserRole))
        self.stack.setCurrentIndex(1)

    def new_patient(self):
        d = PatientDialog(self.repo, None, self)
        if d.exec():
            self.refresh()
            for r in range(self.list.count()):
                if self.list.item(r).data(Qt.UserRole) == d.patient.id:
                    self.list.setCurrentRow(r)
                    self.select(self.list.item(r))


    def import_workbook(self):
        """Importa uma ou várias planilhas. Planilhas do mesmo paciente (ex.: 6 avaliações por arquivo) viram um só."""
        paths, _ = QFileDialog.getOpenFileNames(self, "Escolher planilhas (pode marcar várias)", str(Path.home()),
                                                "Planilhas Excel (*.xlsx *.xlsm)")
        if not paths:
            return
        groups, errors = read_workbooks(paths)
        if errors:
            QMessageBox.warning(self, "Importar planilhas", "Não consegui ler:\n" + "\n".join(errors))
        last_id = None
        s = self.get_settings()
        for n, wb in enumerate(groups, start=1):
            step = f" ({n} de {len(groups)})" if len(groups) > 1 else ""
            existing = [p for p in self.repo.list_patients(wb.patient.name, True)
                        if p.name.strip().lower() == wb.patient.name.strip().lower()]
            patient = None
            if existing:
                ask = QMessageBox.question(
                    self, "Paciente já cadastrado" + step,
                    f"Já existe um paciente chamado {existing[0].name}.\n\nAdicionar estas avaliações a ele?\n"
                    "(Escolha Não para cadastrar como outro paciente.)",
                    QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Yes)
                if ask == QMessageBox.Cancel:
                    break
                if ask == QMessageBox.Yes:
                    patient = existing[0]
            if patient is None:
                note = ("A planilha não tem a data de nascimento: informe para que a idade seja calculada corretamente."
                        if wb.birth_missing else "Confira os dados lidos da planilha.")
                d = PatientDialog(self.repo, wb.patient, self, title="Importar paciente" + step, note=note)
                if not d.exec():
                    continue
                patient = d.patient
            if wb.assessments:
                ImportDialog(self.repo, patient, wb, s.default_equation, s.default_target_fat_pct, self).exec()
            else:
                QMessageBox.information(self, "Importar planilha", f"{patient.name}: a planilha não tem medidas preenchidas.")
            last_id = patient.id
        self.refresh()
        for r in range(self.list.count()):
            if self.list.item(r).data(Qt.UserRole) == last_id:
                self.list.setCurrentRow(r)
                self.select(self.list.item(r))


# ------------------------------------------------------------------ configurações
class SettingsPage(QWidget):
    applied = Signal()
    restored = Signal()          # dados substituídos por um backup: a lista de pacientes precisa recarregar

    def __init__(self, settings: Settings, conn: sqlite3.Connection):
        super().__init__()
        self.settings, self.conn = settings, conn
        title = QLabel("Configurações"); title.setObjectName("title")

        # aparência
        self.theme = QComboBox()
        for key, pal in PALETTES.items():
            self.theme.addItem(pal["label"], key)
        self.theme.setCurrentIndex(self.theme.findData(settings.theme))
        self.accent = QLineEdit(settings.custom_accent); self.accent.setPlaceholderText("#RRGGBB (opcional)")
        pick = QPushButton("Escolher cor…"); pick.clicked.connect(self.pick_color)
        clear = QPushButton("Usar a da paleta"); clear.clicked.connect(lambda: self.accent.setText(""))
        accent_row = QHBoxLayout()
        for w in (self.accent, pick, clear):
            accent_row.addWidget(w)
        self.dark = QCheckBox("Modo escuro (o PDF continua claro)"); self.dark.setChecked(settings.dark_mode)
        # aparência vale na hora, sem precisar de "Salvar"
        self.theme.currentIndexChanged.connect(self.apply_look)
        self.dark.toggled.connect(self.apply_look)
        self.accent.editingFinished.connect(self.apply_look)
        clear.clicked.connect(self.apply_look)
        self.font = QComboBox()
        for label, px in (("Pequena", 12), ("Normal", 13), ("Grande", 15), ("Muito grande", 17)):
            self.font.addItem(label, px)
        self.font.setCurrentIndex(max(0, self.font.findData(settings.font_size)))
        self.font.currentIndexChanged.connect(self.apply_look)
        look = QGroupBox("Aparência"); f1 = QFormLayout(look)
        f1.addRow("Paleta", self.theme); f1.addRow("Cor de destaque", accent_row)
        f1.addRow("Tamanho da letra", self.font); f1.addRow("", self.dark)

        # pastas
        self.reports = QLineEdit(settings.reports_dir); self.reports.setPlaceholderText(str(settings.resolved_reports_dir()))
        self.backups = QLineEdit(settings.backup_dir); self.backups.setPlaceholderText(str(settings.resolved_backup_dir()))
        folders = QGroupBox("Pastas"); f2 = QFormLayout(folders)
        f2.addRow("Relatórios (PDF)", self.folder_row(self.reports))
        f2.addRow("Backups", self.folder_row(self.backups))
        self.auto_backup = QCheckBox("Fazer backup automático ao fechar o programa")
        self.auto_backup.setChecked(settings.auto_backup)
        self.keep = QSpinBox(); self.keep.setRange(1, 100); self.keep.setValue(settings.backup_keep)
        self.keep.setSuffix(" cópias")
        bk = QPushButton("Fazer backup agora"); bk.clicked.connect(self.backup_now)
        rs = QPushButton("Restaurar de um backup…"); rs.clicked.connect(self.restore_backup)
        ex = QPushButton("Exportar todos os dados (Excel/CSV)…"); ex.clicked.connect(self.export_all)
        btns = QHBoxLayout()
        for b in (bk, rs, ex):
            btns.addWidget(b)
        f2.addRow("", self.auto_backup); f2.addRow("Manter as últimas", self.keep); f2.addRow("", btns)

        # cálculos
        self.equation = QComboBox()
        for key in EQUATIONS["M"]:
            self.equation.addItem(LABELS.get(key, key), key)
        self.equation.setCurrentIndex(max(0, self.equation.findData(settings.default_equation)))
        self.target = QDoubleSpinBox(); self.target.setRange(1, 99); self.target.setDecimals(1); self.target.setSuffix(" %")
        self.target.setValue(settings.default_target_fat_pct)
        self.summary = QCheckBox("Incluir página de resumo no relatório (texto + Inicial × Anterior × Atual)")
        self.summary.setChecked(settings.report_summary_page)
        self.prefill = QCheckBox("Nova avaliação já vem com estatura, envergadura e diâmetros da anterior")
        self.prefill.setChecked(settings.prefill_stable)
        calc = QGroupBox("Padrões para a 1ª avaliação de cada paciente"); f3 = QFormLayout(calc)
        f3.addRow("", self.summary); f3.addRow("", self.prefill)
        f3.addRow("Equação de % de gordura", self.equation); f3.addRow("Meta de gordura inicial", self.target)
        hint = QLabel("A meta é de cada avaliação: ao criar uma nova, ela começa com a da avaliação anterior do mesmo paciente e pode ser mudada.")
        hint.setObjectName("muted"); hint.setWordWrap(True); f3.addRow("", hint)

        # profissional
        self.pname = QLineEdit(settings.professional_name)
        self.preg = QLineEdit(settings.professional_registry)
        self.pcontact = QLineEdit(settings.professional_contact)
        self.logo = QLineEdit(settings.logo_path)
        logo_row = QHBoxLayout(); logo_row.addWidget(self.logo)
        lb = QPushButton("Escolher…"); lb.clicked.connect(self.pick_logo); logo_row.addWidget(lb)
        prof = QGroupBox("Seus dados no relatório"); f4 = QFormLayout(prof)
        f4.addRow("Nome", self.pname); f4.addRow("Registro profissional", self.preg)
        f4.addRow("Contato", self.pcontact); f4.addRow("Logo (opcional)", logo_row)

        about = QGroupBox("Sobre"); f5 = QFormLayout(about)
        f5.addRow("Versão", QLabel(__version__))
        f5.addRow("Dados dos pacientes", QLabel(str(settings_mod.app_dir())))
        openf = QPushButton("Abrir pasta de dados"); openf.clicked.connect(lambda: open_file(settings_mod.app_dir()))
        f5.addRow("", openf)
        self.status = QLabel(""); self.status.setObjectName("muted")
        save = QPushButton("Salvar configurações"); save.setObjectName("primary"); save.clicked.connect(self.save)
        inner = QWidget(); il = QVBoxLayout(inner)
        for g in (look, folders, calc, prof, about):
            il.addWidget(g)
        il.addWidget(save, 0, Qt.AlignLeft); il.addWidget(self.status); il.addStretch(1)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(inner); sc.setFrameShape(QFrame.NoFrame)
        lay = QVBoxLayout(self); lay.addWidget(title); lay.addWidget(sc)

    def folder_row(self, edit: QLineEdit) -> QHBoxLayout:
        row = QHBoxLayout(); row.addWidget(edit)
        b = QPushButton("Escolher…")
        b.clicked.connect(lambda: self.pick_folder(edit))
        row.addWidget(b)
        return row

    def pick_folder(self, edit: QLineEdit):
        d = QFileDialog.getExistingDirectory(self, "Escolher pasta", edit.text() or str(Path.home()))
        if d:
            edit.setText(d)

    def pick_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Escolher logo", str(Path.home()), "Imagens (*.png *.jpg *.jpeg)")
        if f:
            self.logo.setText(f)

    def pick_color(self):
        c = QColorDialog.getColor(QColor(self.accent.text() or self.settings.colors()["accent"]), self, "Cor de destaque")
        if c.isValid():
            self.accent.setText(c.name().upper())
            self.apply_look()

    def apply_look(self, *_):
        """Aplica e grava só a aparência (paleta, cor, modo escuro, letra) assim que muda."""
        accent = self.accent.text().strip()
        if accent and not re.match(r"^#[0-9a-fA-F]{6}$", accent):
            return                                    # cor ainda incompleta: espera o usuário terminar
        new = Settings(**{**self.settings.__dict__, "theme": self.theme.currentData(), "custom_accent": accent,
                          "dark_mode": self.dark.isChecked(), "font_size": self.font.currentData()})
        if new == self.settings:
            return
        try:
            settings_mod.save(new)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Aparência", str(e))
            return
        self.settings.__dict__.update(new.__dict__)
        self.applied.emit()

    def backup_now(self):
        try:
            dest = services.backup_database(self.conn, Path(self.backups.text()) if self.backups.text()
                                            else self.settings.resolved_backup_dir())
        except Exception as ex:
            QMessageBox.critical(self, "Backup", f"Não foi possível fazer o backup:\n{ex}")
            return
        self.status.setText(f"Backup salvo em {dest}")

    def restore_backup(self):
        folder = Path(self.backups.text()) if self.backups.text() else self.settings.resolved_backup_dir()
        path, _ = QFileDialog.getOpenFileName(self, "Escolher o backup a restaurar", str(folder), "Backups (*.db)")
        if not path:
            return
        try:
            services.validate_backup(Path(path))
        except ValueError as ex:
            QMessageBox.warning(self, "Restaurar backup", str(ex))
            return
        if QMessageBox.question(
                self, "Restaurar backup",
                "Isto SUBSTITUI todos os pacientes e avaliações atuais pelos do backup escolhido.\n\n"
                "Uma cópia dos dados de agora será guardada antes, para o caso de você se arrepender.\n\nContinuar?"
        ) != QMessageBox.Yes:
            return
        try:
            safety = services.restore_database(self.conn, Path(path), folder)
        except Exception as ex:
            QMessageBox.critical(self, "Restaurar backup", f"Não foi possível restaurar:\n{ex}")
            return
        self.status.setText(f"Backup restaurado. Cópia dos dados anteriores: {safety}")
        self.restored.emit()

    def export_all(self):
        base = self.settings.resolved_reports_dir() / "NutriHR-dados"
        path, chosen = QFileDialog.getSaveFileName(self, "Exportar todos os dados", str(base), "Excel (*.xlsx);;CSV (*.csv)")
        if not path:
            return
        from ..db import Repository
        try:
            repo = Repository(self.conn)
            out = export_csv(repo, path) if "csv" in chosen.lower() or path.lower().endswith(".csv") \
                else export_xlsx(repo, path if path.lower().endswith(".xlsx") else path + ".xlsx")
        except Exception as ex:
            QMessageBox.critical(self, "Exportar", f"Não foi possível exportar:\n{ex}")
            return
        self.status.setText(f"Dados exportados em {out}")
        open_file(out.parent)

    def save(self):
        s = self.settings
        new = Settings(**{**s.__dict__, "theme": self.theme.currentData(), "custom_accent": self.accent.text().strip(),
                          "reports_dir": self.reports.text().strip(), "backup_dir": self.backups.text().strip(),
                          "dark_mode": self.dark.isChecked(), "font_size": self.font.currentData(),
                          "report_summary_page": self.summary.isChecked(), "prefill_stable": self.prefill.isChecked(),
                          "auto_backup": self.auto_backup.isChecked(), "backup_keep": self.keep.value(),
                          "default_equation": self.equation.currentData(),
                          "default_target_fat_pct": self.target.value(),
                          "professional_name": self.pname.text().strip(),
                          "professional_registry": self.preg.text().strip(),
                          "professional_contact": self.pcontact.text().strip(), "logo_path": self.logo.text().strip()})
        try:
            settings_mod.save(new)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Configurações", str(e))
            return
        s.__dict__.update(new.__dict__)               # mantém o mesmo objeto, que as outras telas já usam
        self.status.setText("Configurações salvas.")
        self.applied.emit()
