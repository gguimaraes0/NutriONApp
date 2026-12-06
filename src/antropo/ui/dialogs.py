"""Janelas de cadastro: paciente e avaliação (com cálculo ao vivo)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget)

from ..calc import EQUATIONS, LABELS
from ..db import Patient, Repository, ValidationError
from ..report.pdf import fmt
from ..viewmodels import MEASURE_GROUPS, AssessmentForm
from ..db import Assessment
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView


def to_qdate(d: date) -> QDate:
    return QDate(d.year, d.month, d.day)


def from_qdate(q: QDate) -> date:
    return date(q.year(), q.month(), q.day())


def fit_to_screen(dlg, width: int, height: int) -> None:
    """Tamanho desejado, mas nunca maior que a área útil da tela (notebooks pequenos, escala de 125%/150%)."""
    from PySide6.QtWidgets import QApplication
    screen = QApplication.primaryScreen()
    if screen:
        a = screen.availableGeometry()
        width, height = min(width, int(a.width() * 0.96)), min(height, int(a.height() * 0.92))
    dlg.resize(width, height)


from ..importer import same_measures  # noqa: E402

CALENDAR_TEXT = "#2A1D16"          # cor dos dias do calendário; o tema atualiza (claro/escuro)


def set_calendar_text(color: str) -> None:
    global CALENDAR_TEXT
    CALENDAR_TEXT = color


def make_date_edit(d: Optional[date]) -> QDateEdit:
    e = QDateEdit()
    e.setCalendarPopup(True)
    e.setDisplayFormat("dd/MM/yyyy")
    e.setDate(to_qdate(d or date.today()))
    cal = e.calendarWidget()                       # fins de semana em vermelho ficavam ilegíveis no fundo escuro
    plain = QTextCharFormat()
    plain.setForeground(QColor(CALENDAR_TEXT))
    for day in (Qt.Monday, Qt.Tuesday, Qt.Wednesday, Qt.Thursday, Qt.Friday, Qt.Saturday, Qt.Sunday):
        cal.setWeekdayTextFormat(day, plain)
    cal.setHeaderTextFormat(plain)
    return e


class PatientDialog(QDialog):
    LANGS = (("Português", "pt"), ("English", "en"), ("Español", "es"))

    def __init__(self, repo: Repository, patient: Optional[Patient] = None, parent=None, title: str = "",
                 note: str = ""):
        super().__init__(parent)
        self.repo, self.patient = repo, patient
        self.setWindowTitle(title or ("Editar paciente" if patient and patient.id else "Novo paciente"))
        self.setMinimumWidth(460)
        form = QFormLayout()
        self.name = QLineEdit()
        self.sex = QComboBox(); self.sex.addItem("Masculino", "M"); self.sex.addItem("Feminino", "F")
        self.birth = make_date_edit(date(1990, 1, 1))
        self.athlete = QCheckBox("É atleta")
        self.sport = QLineEdit(); self.sport.setPlaceholderText("Modalidade")
        self.company = QLineEdit(); self.company.setPlaceholderText("Empresa / clube (opcional)")
        self.email = QLineEdit(); self.phone = QLineEdit()
        self.language = QComboBox()
        for label, v in self.LANGS:
            self.language.addItem(label, v)
        self.notes = QPlainTextEdit(); self.notes.setFixedHeight(70)
        for label, w in (("Nome *", self.name), ("Sexo *", self.sex), ("Nascimento *", self.birth),
                         ("", self.athlete), ("Modalidade", self.sport),
                         ("Empresa", self.company), ("E-mail", self.email), ("Telefone", self.phone),
                         ("Idioma do relatório", self.language), ("Observações", self.notes)):
            form.addRow(label, w)
        self.sport.setEnabled(False)
        self.athlete.toggled.connect(self.sport.setEnabled)
        if patient:
            self.name.setText(patient.name)
            self.sex.setCurrentIndex(self.sex.findData(patient.sex))
            self.birth.setDate(to_qdate(patient.birth_date))
            self.athlete.setChecked(patient.athlete)
            self.sport.setText(patient.sport); self.company.setText(patient.company)
            self.email.setText(patient.email); self.phone.setText(patient.phone)
            self.language.setCurrentIndex(self.language.findData(patient.language))
            self.notes.setPlainText(patient.notes)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Salvar")
        buttons.button(QDialogButtonBox.Save).setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        if note:
            n = QLabel(note); n.setWordWrap(True); n.setStyleSheet("color:#A66A00;")
            lay.addWidget(n)
        lay.addLayout(form)
        lay.addWidget(buttons)

    def _save(self):
        p = self.patient or Patient("", "M", date(1990, 1, 1))
        p.name = self.name.text()
        p.sex = self.sex.currentData()
        p.birth_date = from_qdate(self.birth.date())
        p.athlete = self.athlete.isChecked()
        p.sport = self.sport.text().strip() if p.athlete else ""
        p.company, p.email, p.phone = self.company.text().strip(), self.email.text().strip(), self.phone.text().strip()
        p.language = self.language.currentData()
        p.notes = self.notes.toPlainText()
        try:
            if p.id is None:
                self.repo.add_patient(p)
            else:
                self.repo.update_patient(p)
        except ValidationError as e:
            QMessageBox.warning(self, "Verifique os dados", str(e))
            return
        self.patient = p
        self.accept()


class AssessmentDialog(QDialog):
    """Digitação das medidas com erro técnico e aviso de 3ª medida em tempo real, e prévia dos resultados."""

    def __init__(self, repo: Repository, patient: Patient, assessment=None, default_equation="guedes",
                 default_target=20.0, parent=None, previous=None):
        super().__init__(parent)
        self.repo, self.patient, self.assessment = repo, patient, assessment
        self.form = AssessmentForm(patient, assessment, default_equation, default_target, previous)
        self.setWindowTitle(f"{'Editar' if assessment else 'Nova'} avaliação - {patient.name}")
        fit_to_screen(self, 1080, 720)
        self.edits: Dict[str, List[QLineEdit]] = {}
        self.final_labels: Dict[str, QLabel] = {}
        self.msg_labels: Dict[str, QLabel] = {}

        # ---- cabeçalho (data, equação, meta)
        self.date = make_date_edit(self.form.date)
        self.equation = QComboBox()
        for key in EQUATIONS[patient.sex]:
            self.equation.addItem(LABELS.get(key, key), key)
        self.equation.setCurrentIndex(max(0, self.equation.findData(self.form.equation)))
        self.target = QDoubleSpinBox(); self.target.setRange(1, 99); self.target.setDecimals(1)
        self.target.setSuffix(" %"); self.target.setValue(self.form.target_fat_pct)
        self.visit_on = QCheckBox("Marcar retorno"); self.visit_on.setChecked(self.form.next_visit is not None)
        self.visit = make_date_edit(self.form.next_visit or (date.today() + timedelta(days=30)))
        self.visit.setEnabled(self.visit_on.isChecked())
        self.visit_on.toggled.connect(self.visit.setEnabled)
        top = QHBoxLayout()
        for text, w in (("Data da avaliação", self.date), ("Equação de % de gordura", self.equation),
                        ("Meta de gordura", self.target), ("Próximo retorno (opcional)", self.visit_on)):
            col = QVBoxLayout(); lab = QLabel(text); lab.setObjectName("muted")
            col.addWidget(lab); col.addWidget(w); top.addLayout(col)
        top.addWidget(self.visit, 0, Qt.AlignBottom)
        top.addStretch(1)
        self.copied = QLabel("")
        if self.form.prefilled:
            self.copied.setText("Copiado da avaliação anterior (confira se mudou): " + ", ".join(self.form.prefilled))
            self.copied.setWordWrap(True); self.copied.setStyleSheet("color:#A66A00;")

        # ---- medidas
        inner = QWidget(); inner_lay = QVBoxLayout(inner)
        for title, items in MEASURE_GROUPS:
            box = QGroupBox(title); grid = QGridLayout(box)
            for c, h in enumerate(("", "1ª", "2ª", "3ª", "Final", "")):
                lab = QLabel(h); lab.setObjectName("muted"); lab.setAlignment(Qt.AlignCenter)
                grid.addWidget(lab, 0, c)
            for r, (key, label, unit) in enumerate(items, start=1):
                grid.addWidget(QLabel(f"{label} ({unit})"), r, 0)
                row = []
                for i in range(3):
                    e = QLineEdit(self.form.text(key, i)); e.setFixedWidth(72); e.setAlignment(Qt.AlignRight)
                    e.textChanged.connect(lambda text, k=key, idx=i: self._changed(k, idx, text))
                    row.append(e); grid.addWidget(e, r, 1 + i)
                self.edits[key] = row
                fl = QLabel("-"); fl.setFixedWidth(60); fl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                ml = QLabel(""); ml.setObjectName("muted")
                self.final_labels[key], self.msg_labels[key] = fl, ml
                grid.addWidget(fl, r, 4); grid.addWidget(ml, r, 5)
            grid.setColumnStretch(5, 1)
            inner_lay.addWidget(box)
        inner_lay.addStretch(1)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(inner)
        scroll.setFrameShape(QFrame.NoFrame)

        # ---- prévia
        self.preview = QLabel("Preencha ao menos massa e estatura para ver os resultados.")
        self.preview.setWordWrap(True); self.preview.setTextFormat(Qt.RichText)
        self.preview.setAlignment(Qt.AlignTop)
        card = QFrame(); card.setObjectName("card"); card.setFixedWidth(250)
        cl = QVBoxLayout(card)
        head = QLabel("<b>Resultados ao vivo</b>"); cl.addWidget(head); cl.addWidget(self.preview, 1)
        self.pending = QLabel(""); self.pending.setWordWrap(True); self.pending.setStyleSheet("color:#A66A00;")
        cl.addWidget(self.pending)

        self.notes = QPlainTextEdit(self.form.notes); self.notes.setPlaceholderText("Observações da avaliação")
        self.notes.setFixedHeight(54)
        self.guidance = QPlainTextEdit(self.form.guidance)
        self.guidance.setPlaceholderText("Orientações para o paciente (saem no relatório do paciente: alimentação, treino, retorno...)")
        self.guidance.setFixedHeight(64)
        self.error = QLabel(""); self.error.setStyleSheet("color:#B3261E;"); self.error.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Salvar avaliação")
        buttons.button(QDialogButtonBox.Save).setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._save); buttons.rejected.connect(self.reject)

        body = QHBoxLayout(); body.addWidget(scroll, 1); body.addWidget(card)
        lay = QVBoxLayout(self)
        lay.addLayout(top); lay.addWidget(self.copied); lay.addLayout(body, 1); lay.addWidget(self.guidance); lay.addWidget(self.notes); lay.addWidget(self.error)
        lay.addWidget(buttons)
        self.date.dateChanged.connect(self._header_changed)
        self.equation.currentIndexChanged.connect(self._header_changed)
        self.target.valueChanged.connect(self._header_changed)
        for k in self.edits:
            self._refresh_row(k)
        self._refresh_preview()

    # ---- reações
    def _changed(self, key: str, idx: int, text: str):
        self.form.set(key, idx, text)
        self._refresh_row(key)
        self._refresh_preview()

    def _header_changed(self, *_):
        self.form.date = from_qdate(self.date.date())
        self.form.equation = self.equation.currentData()
        self.form.target_fat_pct = self.target.value()
        self._refresh_preview()

    def _refresh_row(self, key: str):
        s = self.form.status(key)
        self.final_labels[key].setText(fmt(s.consolidated.final, 1))
        self.msg_labels[key].setText(s.message)
        for i, e in enumerate(self.edits[key]):
            state = ("invalid" if i in s.invalid else "warn" if (s.needs_third and i == 2) or i in s.unusual else "")
            if e.property("state") != state:
                e.setProperty("state", state)
                e.style().unpolish(e); e.style().polish(e)

    def _refresh_preview(self):
        errs = self.form.errors()
        self.error.setText("  |  ".join(errs))
        pend = self.form.pending_third()
        self.pending.setText("3ª medida pendente: " + ", ".join(pend) if pend else "")
        r = self.form.preview()
        if r is None:
            self.preview.setText("Preencha ao menos massa e estatura para ver os resultados.")
            return
        rows = [("IMC", fmt(r.bmi, 1)), ("% de gordura", fmt(r.fat_pct, 1, True)), ("Massa gorda (kg)", fmt(r.fat_mass, 1)),
                ("Massa magra (kg)", fmt(r.lean_mass, 1)), ("Soma de 6 dobras (mm)", fmt(r.sum6_skinfolds, 0)),
                ("Massa muscular (kg)", fmt(r.muscle_mass, 1)), ("Índice músculo-ósseo", fmt(r.muscle_bone_index, 2)),
                ("Endo / Meso / Ecto", f"{fmt(r.endomorphy)} / {fmt(r.mesomorphy)} / {fmt(r.ectomorphy)}")]
        self.preview.setText("<table width='100%' cellspacing='6'>" + "".join(
            f"<tr><td>{a}</td><td align='right'><b>{b}</b></td></tr>" for a, b in rows) + "</table>")

    def _save(self):
        self._header_changed()
        self.form.notes = self.notes.toPlainText()
        self.form.guidance = self.guidance.toPlainText().strip()
        self.form.next_visit = from_qdate(self.visit.date()) if self.visit_on.isChecked() else None
        odd = self.form.unusual_values()
        if odd and QMessageBox.question(
                self, "Valores incomuns",
                "Estas medidas estão fora do esperado e podem ser erro de digitação:\n\n- " + "\n- ".join(odd)
                + "\n\nSalvar mesmo assim?") != QMessageBox.Yes:
            return
        pend = self.form.pending_third()
        if pend and QMessageBox.question(
                self, "3ª medida pendente",
                "Estas medidas passaram do erro técnico aceitável e ainda não têm a 3ª coleta:\n\n- "
                + "\n- ".join(pend) + "\n\nSalvar mesmo assim?") != QMessageBox.Yes:
            return
        try:
            a = self.form.to_assessment(self.assessment.id if self.assessment else None)
            if a.id is None:
                self.assessment = self.repo.add_assessment(a)
            else:
                self.repo.update_assessment(a)
                self.assessment = a
        except (ValueError, ValidationError) as e:
            QMessageBox.warning(self, "Verifique os dados", str(e))
            return
        self.accept()


class ImportDialog(QDialog):
    """Escolha de quais avaliações da planilha entram para o paciente já cadastrado."""

    def __init__(self, repo: Repository, patient: Patient, workbook, equation: str, target: float, parent=None):
        super().__init__(parent)
        self.repo, self.patient, self.equation, self.target = repo, patient, equation, target
        self.items = workbook.assessments
        self.existing = repo.list_assessments(patient.id)
        self.imported = 0
        self.setWindowTitle(f"Importar avaliações - {patient.name}")
        fit_to_screen(self, 760, 460)
        hint = QLabel("Marque as avaliações que deseja importar e confira as datas. Avaliações sem data na planilha "
                      "ficam desmarcadas: informe a data para importá-las.")
        hint.setWordWrap(True)
        self.table = QTableWidget(len(self.items), 5)
        self.table.setHorizontalHeaderLabels(["Importar", "Arquivo / aba", "Data da avaliação", "Medidas", "Situação"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.edits = []
        for r, a in enumerate(self.items):
            chk = QTableWidgetItem(); chk.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            dup = a.date is not None and any(x.date == a.date and same_measures(x.measures, a.measures)
                                             for x in self.existing)
            chk.setCheckState(Qt.Checked if a.date and not dup else Qt.Unchecked)
            self.table.setItem(r, 0, chk)
            self.table.setItem(r, 1, QTableWidgetItem(f"{a.source} · {a.tab}" if a.source else a.tab))
            e = make_date_edit(a.date)
            self.edits.append(e)
            self.table.setCellWidget(r, 2, e)
            n = QTableWidgetItem(str(len(a.measures))); n.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 3, n)
            status = QTableWidgetItem("Já cadastrada neste paciente" if dup else
                                      "Pronta para importar" if a.date else "Sem data na planilha: informe a data")
            if dup:
                status.setForeground(QColor("#6B6B6B"))
            if not a.date:
                status.setForeground(QColor("#B26A00"))
                e.dateChanged.connect(lambda _d, row=r: self._date_set(row))
            self.table.setItem(r, 4, status)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(2, 150)
        self.table.verticalHeader().setDefaultSectionSize(40)
        from PySide6.QtWidgets import QPushButton
        all_on = QPushButton("Marcar todas"); all_off = QPushButton("Desmarcar todas")
        all_on.clicked.connect(lambda: self._mark_all(Qt.Checked)); all_off.clicked.connect(lambda: self._mark_all(Qt.Unchecked))
        marks = QHBoxLayout(); marks.addWidget(all_on); marks.addWidget(all_off); marks.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Importar")
        buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Pular")
        buttons.accepted.connect(self._import); buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(hint); lay.addLayout(marks); lay.addWidget(self.table, 1); lay.addWidget(buttons)

    def _mark_all(self, state):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(state)

    def _date_set(self, row: int):
        self.table.item(row, 0).setCheckState(Qt.Checked)
        self.table.item(row, 4).setText("Pronta para importar")
        self.table.item(row, 4).setForeground(QColor(self.palette().text().color()))

    def _import(self):
        problems = []
        for r, a in enumerate(self.items):
            if self.table.item(r, 0).checkState() != Qt.Checked:
                continue
            try:
                self.repo.add_assessment(Assessment(self.patient.id, from_qdate(self.edits[r].date()),
                                                    a.measures, self.equation, self.target))
                self.imported += 1
            except (ValidationError, ValueError) as e:
                problems.append(f"{a.tab}: {e}")
        if problems:
            QMessageBox.warning(self, "Algumas avaliações não foram importadas", "\n".join(problems))
        self.accept()


class TrashDialog(QDialog):
    """Avaliações excluídas do paciente: dá para recuperar ou apagar de vez."""

    def __init__(self, repo: Repository, patient: Patient, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QPushButton
        self.repo, self.patient, self.changed = repo, patient, False
        self.setWindowTitle(f"Lixeira - {patient.name}")
        fit_to_screen(self, 460, 360)
        self.list = QListWidget()
        self.info = QLabel("As avaliações aqui podem ser recuperadas. Itens com mais de 60 dias são apagados "
                           "automaticamente.")
        self.info.setWordWrap(True); self.info.setObjectName("muted")
        self.btn_restore = QPushButton("Recuperar"); self.btn_restore.setObjectName("primary")
        self.btn_purge = QPushButton("Apagar de vez"); self.btn_purge.setObjectName("danger")
        close = QPushButton("Fechar")
        self.btn_restore.clicked.connect(self._restore)
        self.btn_purge.clicked.connect(self._purge)
        close.clicked.connect(self.accept)
        row = QHBoxLayout(); row.addWidget(self.btn_restore); row.addWidget(self.btn_purge); row.addStretch(1)
        row.addWidget(close)
        lay = QVBoxLayout(self); lay.addWidget(self.info); lay.addWidget(self.list, 1); lay.addLayout(row)
        self._fill()

    def _fill(self):
        from PySide6.QtWidgets import QListWidgetItem
        self.list.clear()
        for a in self.repo.list_deleted_assessments(self.patient.id):
            it = QListWidgetItem(f"Avaliação de {a.date.strftime('%d/%m/%Y')}   ({len(a.measures)} medidas)")
            it.setData(Qt.UserRole, a.id)
            self.list.addItem(it)
        empty = self.list.count() == 0
        self.btn_restore.setEnabled(not empty); self.btn_purge.setEnabled(not empty)
        if empty:
            self.info.setText("A lixeira está vazia.")

    def _selected(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _restore(self):
        aid = self._selected()
        if aid is not None:
            self.repo.restore_assessment(aid)
            self.changed = True
            self._fill()

    def _purge(self):
        aid = self._selected()
        if aid is not None and QMessageBox.question(
                self, "Apagar de vez", "Apagar esta avaliação definitivamente? Isso não pode ser desfeito.") == QMessageBox.Yes:
            self.repo.purge_assessment(aid)
            self._fill()
