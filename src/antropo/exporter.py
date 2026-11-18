"""Exporta os dados para Excel (.xlsx) ou CSV: todos os pacientes ou só um."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, List, Optional

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import services
from .calc import MEASURE_KEYS
from .db import Patient, Repository
from .viewmodels import LABELS, SUMMARY_ROWS, _val

SEX = {"M": "Masculino", "F": "Feminino"}
PATIENT_HEAD = ["Paciente", "Sexo", "Nascimento", "Atleta", "Modalidade", "Empresa", "E-mail", "Telefone",
                "Arquivado", "Observações"]


def _patients(repo: Repository, patient_id: Optional[int]) -> List[Patient]:
    if patient_id is not None:
        p = repo.get_patient(patient_id)
        if p is None:
            raise ValueError("Paciente não encontrado")
        return [p]
    return repo.list_patients("", True)


def _patient_row(p: Patient) -> List[Any]:
    return [p.name, SEX[p.sex], p.birth_date, "Sim" if p.athlete else "Não", p.sport, p.company, p.email, p.phone,
            "Sim" if p.archived else "Não", p.notes]


def _fix(v: Any, nd: int = 3) -> Any:
    return None if v is None else round(v, nd)


def assessment_table(repo: Repository, patient_id: Optional[int] = None):
    """(cabeçalho, linhas) da planilha "Avaliações": medidas finais + resultados calculados."""
    head = ["Paciente", "Av.", "Data", "Equação", "Meta de gordura (%)"] + \
           [LABELS[k] if not LABELS[k].startswith("Dobras") else LABELS[k] for k in MEASURE_KEYS] + \
           [f"{label}" for label, *_ in SUMMARY_ROWS] + ["Observações"]
    rows = []
    for p in _patients(repo, patient_id):
        for e in services.history(repo, p.id):
            r = e.results
            measures = [_fix(r.measures[k].final) for k in MEASURE_KEYS]
            results = [_fix(_val(fn, r) * 100 if pct and _val(fn, r) is not None else _val(fn, r), nd + 2)
                       for _, fn, nd, pct in SUMMARY_ROWS]
            rows.append([p.name, e.number, e.assessment.date, e.assessment.equation, e.assessment.target_fat_pct]
                        + measures + results + [e.assessment.notes])
    return head, rows


def _raw_rows(repo: Repository, patient_id: Optional[int]):
    rows = []
    for p in _patients(repo, patient_id):
        for e in services.history(repo, p.id):
            for k in MEASURE_KEYS:
                raw = e.assessment.measures.get(k)
                if raw:
                    c = e.results.measures[k]
                    rows.append([p.name, e.number, e.assessment.date, LABELS[k], *(raw + [None] * 3)[:3], _fix(c.final)])
    return rows


def export_xlsx(repo: Repository, path: Path | str, patient_id: Optional[int] = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Pacientes"
    ws.append(PATIENT_HEAD)
    for p in _patients(repo, patient_id):
        ws.append(_patient_row(p))
    head, rows = assessment_table(repo, patient_id)
    ws2 = wb.create_sheet("Avaliações")
    ws2.append(head)
    for r in rows:
        ws2.append(r)
    ws3 = wb.create_sheet("Medidas brutas")
    ws3.append(["Paciente", "Av.", "Data", "Medida", "1ª", "2ª", "3ª", "Valor final"])
    for r in _raw_rows(repo, patient_id):
        ws3.append(r)
    for sheet in wb.worksheets:
        for c in sheet[1]:
            c.font = Font(bold=True)
        sheet.freeze_panes = "A2"
        for i, col in enumerate(sheet.columns, start=1):
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            sheet.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 40)
        for row in sheet.iter_rows(min_row=2):
            for c in row:
                if hasattr(c.value, "year"):
                    c.number_format = "DD/MM/YYYY"
    wb.save(path)
    return path


def export_csv(repo: Repository, path: Path | str, patient_id: Optional[int] = None) -> Path:
    """CSV com ';' e acentos (UTF-8 com BOM), que o Excel em português abre direto."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    head, rows = assessment_table(repo, patient_id)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(head)
        for r in rows:
            w.writerow(["" if v is None else (v.strftime("%d/%m/%Y") if hasattr(v, "strftime")
                                              else str(v).replace(".", ",") if isinstance(v, float) else v)
                        for v in r])
    return path
