"""Importa pacientes e avaliações das planilhas antigas (abas "Av.1", "Av.2"...).

Lê só o que foi digitado (nome, sexo, datas, medidas); os resultados são recalculados pelo programa.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from openpyxl import load_workbook

from .calc import MEASURE_KEYS
from .db import Patient

# linha de cada medida; colunas C, D e H = 1ª, 2ª e 3ª medida
ROWS = {"mass": 10, "height": 11, "sitting_height": 12, "arm_span": 13, "arm_relaxed": 15, "arm_flexed": 16,
        "waist": 17, "hip": 18, "thigh": 19, "calf": 20, "sf_triceps": 22, "sf_subscapular": 23, "sf_biceps": 24,
        "sf_iliac": 25, "sf_supraspinal": 26, "sf_abdominal": 27, "sf_thigh": 28, "sf_calf": 29,
        "d_humerus": 31, "d_wrist": 32, "d_femur": 33}
COLS = ("C", "D", "H")
assert set(ROWS) == set(MEASURE_KEYS)


@dataclass
class ImportedAssessment:
    tab: str
    date: Optional[date]                       # None = a aba não tem data de avaliação
    measures: Dict[str, List[Optional[float]]]


@dataclass
class ImportedWorkbook:
    patient: Patient
    birth_missing: bool
    assessments: List[ImportedAssessment] = field(default_factory=list)
    empty_tabs: List[str] = field(default_factory=list)


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        try:
            v = float(v.strip().replace(",", "."))
        except ValueError:
            return None
    if isinstance(v, (int, float)) and 0 < v < 1000:
        return float(v)
    return None


def _date(v: Any) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _text(v: Any) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _row_offset(ws) -> int:
    """As abas Av.2 em diante da planilha têm as medidas 2 linhas acima da Av.1: acha pelo rótulo "Massa corporal"."""
    for r in range(5, 16):
        if _text(ws[f"A{r}"].value).lower().startswith("massa corporal"):
            return r - ROWS["mass"]
    return 0


def read_workbook(path: Path | str) -> ImportedWorkbook:
    wb = load_workbook(str(path), data_only=True, read_only=False)
    tabs = [n for n in wb.sheetnames if n.strip().lower().startswith("av.")]
    if not tabs:
        raise ValueError("Não encontrei abas de avaliação (Av.1, Av.2...) nesta planilha.")
    first = wb[tabs[0]]
    sex_cell = first["F2"].value
    patient = Patient(
        name=_text(first["B2"].value) or Path(str(path)).stem,
        sex="M" if sex_cell in (1, "1", "M", "m") else "F",
        birth_date=_date(first["C3"].value) or date(1990, 1, 1),
        ethnicity={1: "black", -2: "asian"}.get(first["H2"].value, "white"),
        athlete=_text(first["J2"].value).lower().startswith(("s", "y")),
        sport=_text(first["B5"].value), company=_text(first["B6"].value),
        email=_text(first["F4"].value), phone=_text(first["G6"].value))
    result = ImportedWorkbook(patient, birth_missing=_date(first["C3"].value) is None)
    for name in tabs:
        ws = wb[name]
        measures = {}
        off = _row_offset(ws)
        for key, row in ROWS.items():
            vals = [_num(ws[f"{c}{row + off}"].value) for c in COLS]
            if any(v is not None for v in vals):
                measures[key] = vals
        if not measures:
            result.empty_tabs.append(name)
            continue
        result.assessments.append(ImportedAssessment(name, _date(ws["G3"].value), measures))
    result.assessments.sort(key=lambda a: (a.date is None, a.date or date.max, a.tab))
    return result
