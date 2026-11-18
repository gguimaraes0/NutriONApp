"""Página 2 do relatório: resumo em texto e comparação Inicial × Anterior × Atual."""
from __future__ import annotations

from typing import List, Optional

from reportlab.lib.utils import simpleSplit

from ..db import Patient
from ..services import HistoryEntry, age_at
from ..settings import Settings
from .narrative import build_narrative
from .pdf import CW, GAP, H, M, W, Painter, _footer, fmt, fmt_date, fmt_diff

METRICS = [("Massa corporal (kg)", lambda r: r.measures["mass"].final, 1, False),
           ("IMC (kg/m²)", lambda r: r.bmi, 1, False),
           ("% de gordura", lambda r: r.fat_pct, 1, True),
           ("Massa gorda (kg)", lambda r: r.fat_mass, 1, False),
           ("Massa magra (kg)", lambda r: r.lean_mass, 1, False),
           ("Massa muscular (kg)", lambda r: r.muscle_mass, 1, False),
           ("Soma de 6 dobras (mm)", lambda r: r.sum6_skinfolds, 0, False),
           ("Cintura (cm)", lambda r: r.measures["waist"].final, 1, False),
           ("Razão cintura-estatura", lambda r: r.waist_height_ratio, 2, False)]


def _get(fn, res):
    try:
        return None if res is None else fn(res)
    except (KeyError, TypeError):
        return None


def _wrap(text: str, width: float, size: float) -> List[str]:
    return simpleSplit(text, "Helvetica", size, width)


def draw_summary_page(p: Painter, patient: Patient, current: HistoryEntry, previous: HistoryEntry,
                      initial: Optional[HistoryEntry], settings: Settings) -> None:
    top = H - M
    p.text(M, top - 8, "RESUMO DA EVOLUÇÃO", 7.5, True, "accent")
    p.fit(M, top - 32, patient.name, CW - 20, 22, True)
    sex = "Masculino" if patient.sex == "M" else "Feminino"
    age = int(age_at(patient.birth_date, current.assessment.date))
    p.text(M, top - 47, f"Av.{current.number} ({fmt_date(current.assessment.date)})   |   {sex}, {age} anos", 8, False, "muted")
    p.hline(M, W - M, top - 56, "accent", 2)
    y = top - 74

    # ---- texto
    sections = build_narrative(current, previous, initial)
    inner_w = CW - 36
    lines_needed = 0
    for title, bullets in sections:
        lines_needed += 1.6 + sum(len(_wrap(b, inner_w, 9)) for b in bullets) + 0.5
    h = 26 + lines_needed * 12.5
    p.card(M, y, CW, h)
    p.text(M + 14, y - 18, "Em poucas palavras", 9.5, True, "accent")
    ty = y - 36
    for title, bullets in sections:
        p.text(M + 14, ty, title, 8.5, True)
        ty -= 14
        for b in bullets:
            wrapped = _wrap(b, inner_w, 9)
            p.text(M + 16, ty, "•", 9, True, "accent")
            for ln in wrapped:
                p.text(M + 28, ty, ln, 9)
                ty -= 12.5
        ty -= 6
    y -= h + GAP

    # ---- tabela Inicial × Anterior × Atual
    use_initial = initial is not None and initial.number not in (previous.number, current.number)
    row_h = 19.0
    th = 40 + row_h * len(METRICS)
    p.card(M, y, CW, th)
    p.text(M + 14, y - 18, "Comparação entre avaliações", 9.5, True, "accent")
    right = M + CW - 14
    heads = []
    if use_initial:
        heads = [("Inicial", f"Av.{initial.number}"), ("Anterior", f"Av.{previous.number}"), ("Atual", f"Av.{current.number}"),
                 ("Dif. inicial", "→ atual"), ("Dif. anterior", "→ atual")]
    else:
        heads = [("Anterior", f"Av.{previous.number}"), ("Atual", f"Av.{current.number}"), ("Dif.", "→ atual")]
    step = 74.0
    xs = [right - step * (len(heads) - 1 - i) for i in range(len(heads))]
    hy = y - 36
    for (t, sub), x in zip(heads, xs):
        p.text(x, hy, t, 7.5, True, "muted", "r")
        p.text(x, hy - 9, sub, 6.5, False, "muted", "r")
    ry = hy - 12
    p.hline(M + 10, M + CW - 10, ry + 2, width=0.8)
    for label, fn, nd, pct in METRICS:
        ry -= row_h
        a0, a1, a2 = (_get(fn, initial.results if use_initial else None), _get(fn, previous.results),
                      _get(fn, current.results))
        d = lambda x, z: None if x is None or z is None else z - x
        p.text(M + 14, ry, label, 8)
        # (texto, negrito, cor): anteriores em cinza, atual em negrito, diferenças em preto
        if use_initial:
            vals = [(fmt(a0, nd, pct), False, "muted"), (fmt(a1, nd, pct), False, "muted"),
                    (fmt(a2, nd, pct), True, "text"), (fmt_diff(d(a0, a2), nd, pct), False, "text"),
                    (fmt_diff(d(a1, a2), nd, pct), False, "text")]
        else:
            vals = [(fmt(a1, nd, pct), False, "muted"), (fmt(a2, nd, pct), True, "text"),
                    (fmt_diff(d(a1, a2), nd, pct), False, "text")]
        for (txt, bold, colr), x in zip(vals, xs):
            p.text(x, ry, txt, 8, bold, colr, "r")
        p.hline(M + 10, M + CW - 10, ry - 6)
    _footer(p, settings)
