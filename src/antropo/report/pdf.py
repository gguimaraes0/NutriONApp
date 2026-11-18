"""Relatório em PDF (A4, uma página) no formato Anterior × Atual.

Desenhado direto no canvas do reportlab, com a fonte Helvetica embutida (acentos do português
funcionam sem instalar fontes). As cores vêm das configurações do usuário.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..calc import LABELS, Results, references
from ..db import Patient
from ..services import HistoryEntry, age_at
from ..settings import Settings

W, H = A4
M = 28.0
CW = W - 2 * M
GAP = 12.0

CLASS_PT = {"low": "Baixo", "moderate": "Moderado", "high": "Alto", "very_high": "Muito alto"}
CREDIT = ("Metodologia: planilha de Brunno Arnaut Denser, antropometrista ISAK nível 3. "
          "Valores de referência para adultos brasileiros de 18 a 45 anos.")


# ---------------------------------------------------------------- formatação
def fmt(v: Optional[float], nd: int = 1, pct: bool = False) -> str:
    if v is None:
        return "-"
    if pct:
        v *= 100
    return f"{v:.{nd}f}".replace(".", ",")


def fmt_diff(v: Optional[float], nd: int = 1, pct: bool = False, suffix: str = "") -> str:
    if v is None:
        return "-"
    if pct:
        v *= 100
    r = round(v, nd)
    s = f"{0:.{nd}f}" if r == 0 else f"{r:+.{nd}f}"
    return s.replace(".", ",") + suffix


def fmt_range(rng: Tuple[float, float], nd: int = 1, pct: bool = False) -> str:
    return f"{fmt(rng[0], nd, pct)} a {fmt(rng[1], nd, pct)}"


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def safe_filename(text: str) -> str:
    """Remove caracteres proibidos no Windows e espaços sobrando."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text).strip().rstrip(".")
    return re.sub(r"\s+", " ", text) or "relatorio"


def default_filename(patient: Patient, current: HistoryEntry) -> str:
    return safe_filename(f"{patient.name} - Av{current.number} - {current.assessment.date.isoformat()}") + ".pdf"


# ---------------------------------------------------------------- desenho
class Painter:
    def __init__(self, c: canvas.Canvas, colors: Dict[str, str]):
        self.c = c
        self.col = {k: HexColor(v) for k, v in colors.items() if v.startswith("#")}

    def text(self, x, y, s, size=8.0, bold=False, color="text", align="l"):
        c = self.c
        c.setFillColor(self.col[color] if isinstance(color, str) else color)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, str(s))

    def fit(self, x, y, s, max_w, size=8.0, bold=False, color="text"):
        """Texto que encolhe a fonte (até 5 pt) para caber na largura."""
        font = "Helvetica-Bold" if bold else "Helvetica"
        while size > 5 and self.c.stringWidth(str(s), font, size) > max_w:
            size -= 0.5
        self.text(x, y, s, size, bold, color)

    def card(self, x, top, w, h):
        c = self.c
        c.setFillColor(white)
        c.setStrokeColor(self.col["border"])
        c.setLineWidth(0.8)
        c.roundRect(x, top - h, w, h, 6, fill=1, stroke=1)

    def hline(self, x1, x2, y, color="border", width=0.5):
        self.c.setStrokeColor(self.col[color])
        self.c.setLineWidth(width)
        self.c.line(x1, y, x2, y)


Row = Tuple[str, str, str, str, str, bool]   # rótulo, anterior, atual, dif, referência, recuado


def _table(p: Painter, x: float, top: float, w: float, rows: List[Row]) -> float:
    """Tabela Anterior × Atual dentro de um cartão; devolve o y logo abaixo da última linha."""
    xl, xa, xc, xd, xr = x + 10, x + 130, x + 164, x + 202, x + w - 8
    y = top
    for t, xx, al in (("", xl, "l"), ("Ant.", xa, "r"), ("Atual", xc, "r"), ("Dif.", xd, "r"), ("Ref.", xr, "r")):
        p.text(xx, y, t, 7, True, "muted", al)
    y -= 5
    p.hline(x + 8, x + w - 8, y, width=0.8)
    for label, prev, cur, dif, ref, indent in rows:
        y -= 16.5
        p.fit(xl + (8 if indent else 0), y, label, 112 - (8 if indent else 0), 7.5, color="muted" if indent else "text")
        p.text(xa, y, prev, 7.5, False, "muted", "r")
        p.text(xc, y, cur, 8, True, "text", "r")
        p.text(xd, y, dif, 7.5, False, "text", "r")
        p.text(xr, y, ref, 6.5, False, "muted", "r")
        p.hline(x + 8, x + w - 8, y - 5)
    return y - 5


def _val(res: Optional[Results], getter: Callable[[Results], Optional[float]]) -> Optional[float]:
    return None if res is None else getter(res)


def _row(label, prev: Optional[Results], cur: Results, getter, nd=1, pct=False, ref="", dif_nd=None, indent=False) -> Row:
    a, b = _val(prev, getter), getter(cur)
    d = None if a is None or b is None else b - a
    dn = nd if dif_nd is None else dif_nd
    return (label, fmt(a, nd, pct), fmt(b, nd, pct), fmt_diff(d, dn, pct), ref, indent)


def _final(key: str) -> Callable[[Results], Optional[float]]:
    return lambda r: r.measures[key].final


# ---------------------------------------------------------------- blocos
def _header(p: Painter, patient: Patient, cur: HistoryEntry, prev: Optional[HistoryEntry], settings: Settings):
    c = p.c
    top = H - M
    p.text(M, top - 8, "AVALIAÇÃO ANTROPOMÉTRICA  ·  ANTERIOR × ATUAL", 7.5, True, "accent")
    p.fit(M, top - 32, patient.name, CW - 150, 22, True)
    age = age_at(patient.birth_date, cur.assessment.date)
    sex = "Masculino" if patient.sex == "M" else "Feminino"
    prev_txt = f"Anterior: Av.{prev.number} ({fmt_date(prev.assessment.date)})" if prev else "Primeira avaliação"
    p.text(M, top - 47, f"{prev_txt}   |   Atual: Av.{cur.number} ({fmt_date(cur.assessment.date)})   |   {sex}, {int(age)} anos",
           8, False, "muted")
    logo = Path(settings.logo_path) if settings.logo_path else None
    if logo and logo.is_file():
        try:
            img = ImageReader(str(logo))
            iw, ih = img.getSize()
            scale = min(130 / iw, 44 / ih)
            c.drawImage(img, W - M - iw * scale, top - 44, iw * scale, ih * scale, mask="auto")
        except Exception:      # imagem inválida não pode impedir o relatório
            pass
    p.hline(M, W - M, top - 56, "accent", 2)


def _kpis(p: Painter, top: float, patient: Patient, prev: Optional[Results], cur: Results) -> float:
    h = 70.0
    w = (CW - 3 * GAP) / 4
    bmi_ref = fmt_range(references.BMI_REFERENCE)
    items = [
        ("Massa corporal", "kg", _final("mass"), 1, False, ""),
        ("IMC", "kg/m²", lambda r: r.bmi, 1, False, f"Ref.: {bmi_ref} (OMS)"),
        ("Razão cintura-estatura", "", lambda r: r.waist_height_ratio, 2, False, "Ref.: abaixo de 0,50"),
        ("Cintura", "cm", _final("waist"), 0, False, None),
    ]
    for i, (label, unit, getter, nd, pct, ref) in enumerate(items):
        x = M + i * (w + GAP)
        p.card(x, top, w, h)
        a, b = _val(prev, getter), getter(cur)
        d = None if a is None or b is None else b - a
        p.text(x + 10, top - 14, label, 7.5, False, "muted")
        p.text(x + 10, top - 36, fmt(b, nd), 21, True, "text")
        p.text(x + 14 + p.c.stringWidth(fmt(b, nd), "Helvetica-Bold", 21), top - 36, unit, 8, False, "muted")
        p.text(x + 10, top - 49, f"Ant. {fmt(a, nd)}    Dif. {fmt_diff(d, nd)}", 7.5, False, "text")
        if ref is None:     # cartão da cintura mostra a razão cintura-quadril
            ref = f"Cintura-quadril: {fmt(_val(prev, lambda r: r.waist_hip_ratio), 2)} -> {fmt(cur.waist_hip_ratio, 2)}"
        p.text(x + 10, top - 62, ref, 6.5, False, "muted")
    return top - h


def _composition(p: Painter, x: float, top: float, w: float, h: float, prev: Optional[Results], cur: Results):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Composição corporal", 9, True, "text")
    # legenda
    lx = x + w - 92
    p.c.setFillColor(p.col["previous"]); p.c.rect(lx, top - 17, 7, 7, fill=1, stroke=0)
    p.text(lx + 10, top - 16, "Anterior", 7, False, "muted")
    p.c.setFillColor(p.col["accent"]); p.c.rect(lx + 48, top - 17, 7, 7, fill=1, stroke=0)
    p.text(lx + 58, top - 16, "Atual", 7, False, "muted")
    metrics = [("Massa gorda, kg", lambda r: r.fat_mass), ("Massa magra, kg", lambda r: r.lean_mass),
               ("Dobras do tronco, mm", lambda r: r.trunk_skinfolds), ("Dobras do braço, mm", lambda r: r.arm_skinfolds),
               ("Dobras da perna, mm", lambda r: r.leg_skinfolds)]
    bar_x, bar_w = x + 108, w - 108 - 50
    y = top - 30
    for label, g in metrics:
        a, b = _val(prev, g), g(cur)
        vmax = max([v for v in (a, b) if v] or [1])
        p.text(x + 10, y - 13, label, 7.5)
        for k, (v, colr) in enumerate(((a, "previous"), (b, "accent"))):
            by = y - 9 * k - 9
            if v:
                p.c.setFillColor(p.col[colr])
                p.c.roundRect(bar_x, by, max(2.0, bar_w * v / vmax), 7, 1.5, fill=1, stroke=0)
            p.text(x + w - 10, by + 1, fmt(v, 1), 7, k == 1, "text" if k else "muted", "r")
        y -= 34


def _fat_card(p, x, top, w, h, patient, prev, cur):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Gordura corporal", 9, True)
    rows = [
        _row("% Gordura", prev, cur, lambda r: r.fat_pct, 1, True, fmt_range(cur.fat_pct_reference, 0, True) + "%", dif_nd=1),
        _row("Gordura, kg", prev, cur, lambda r: r.fat_mass),
        _row("Massa magra, kg", prev, cur, lambda r: r.lean_mass),
        _row("Soma de 6 dobras, mm", prev, cur, lambda r: r.sum6_skinfolds, 0, False, fmt_range(references.sum6_reference(patient.sex))),
        _row("Escore-z da soma", prev, cur, lambda r: r.z_sum6, 1, False, "-1 a 1"),
    ]
    y = _table(p, x, top - 32, w, rows)
    p.text(x + 10, y - 12, f"% de gordura pela equação de {LABELS[cur.equation]}.", 6.5, False, "muted")
    p.text(x + 10, y - 21, "Soma de 6 dobras: tríceps, subescapular, supraespinal, abdominal, coxa e perna.", 6.5, False, "muted")


def _muscle_card(p, x, top, w, h, patient, prev, cur):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Massa muscular e perímetros", 9, True)
    g = references.LEAN_GIRTH_REFERENCE[patient.sex]
    rows = [
        _row("Massa muscular, kg", prev, cur, lambda r: r.muscle_mass, 1, False, fmt_range(references.muscle_mass_reference(patient.sex))),
        _row("Índice músculo-ósseo", prev, cur, lambda r: r.muscle_bone_index, 2, False, fmt_range(cur.muscle_bone_reference, 2)),
        _row("Massa óssea, kg", prev, cur, lambda r: r.bone_mass),
        _row("Escore-z muscular", prev, cur, lambda r: r.z_muscle, 1, False, "-1 a 1"),
        _row("Braço magro, cm", prev, cur, lambda r: r.lean_arm, 1, False, fmt_range(g["arm"])),
        _row("escore-z", prev, cur, lambda r: r.z_lean_arm_br, 1, False, "-1 a 1", indent=True),
        _row("Coxa magra, cm", prev, cur, lambda r: r.lean_thigh, 1, False, fmt_range(g["thigh"])),
        _row("escore-z", prev, cur, lambda r: r.z_lean_thigh_br, 1, False, "-1 a 1", indent=True),
        _row("Panturrilha magra, cm", prev, cur, lambda r: r.lean_calf, 1, False, fmt_range(g["calf"])),
        _row("escore-z", prev, cur, lambda r: r.z_lean_calf_br, 1, False, "-1 a 1", indent=True),
    ]
    _table(p, x, top - 32, w, rows)


def _somatochart(p: Painter, x, y, w, h, prev: Optional[Results], cur: Results):
    """Somatocarta: X = ectomorfia - endomorfia, Y = 2 * mesomorfia - (endomorfia + ectomorfia).
    Eixos de -8 a 8 (X) e de -8 a 16 (Y), como na carta de Heath & Carter."""
    c = p.c
    xmin, xmax, ymin, ymax = -8.0, 8.0, -8.0, 16.0
    sx, sy = w / (xmax - xmin), h / (ymax - ymin)
    X = lambda v: x + (min(max(v, xmin), xmax) - xmin) * sx
    Y = lambda v: y + (min(max(v, ymin), ymax) - ymin) * sy
    c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["border"]); c.setLineWidth(0.6)
    c.rect(x, y, w, h, fill=1, stroke=1)
    c.setStrokeColor(p.col["border"]); c.setLineWidth(0.4)
    for gx in range(-8, 9, 4):
        c.line(X(gx), y, X(gx), y + h)
    for gy in range(-8, 17, 4):
        c.line(x, Y(gy), x + w, Y(gy))
    c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.7); c.setDash(3, 3)
    c.line(X(0), y, X(0), y + h); c.line(x, Y(0), x + w, Y(0)); c.setDash()
    p.text(x + 4, y + 4, "Endomorfia", 6.5, True, "muted")
    p.text(x + w - 4, y + 4, "Ectomorfia", 6.5, True, "muted", "r")
    p.text(x + w / 2 + 5, y + h - 9, "Mesomorfia", 6.5, True, "muted")
    pts = []
    for res, colr in ((prev, "text"), (cur, "accent")):
        if res is not None and res.soma_x is not None and res.soma_y is not None:
            pts.append((res.soma_x, res.soma_y, colr))
    if len(pts) == 2:
        c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.8)
        c.line(X(pts[0][0]), Y(pts[0][1]), X(pts[1][0]), Y(pts[1][1]))
    for vx, vy, colr in pts:
        c.setFillColor(p.col[colr]); c.setStrokeColor(white); c.setLineWidth(1)
        c.circle(X(vx), Y(vy), 4.2, fill=1, stroke=1)


def _soma_card(p, x, top, w, h, prev, cur):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Somatotipo", 9, True)
    # legenda
    lx = x + w - 92
    p.c.setFillColor(p.col["text"]); p.c.circle(lx + 3, top - 14, 3, fill=1, stroke=0)
    p.text(lx + 10, top - 16, "Anterior", 7, False, "muted")
    p.c.setFillColor(p.col["accent"]); p.c.circle(lx + 51, top - 14, 3, fill=1, stroke=0)
    p.text(lx + 58, top - 16, "Atual", 7, False, "muted")
    _somatochart(p, x + 10, top - 22 - 148, w - 20, 148, prev, cur)
    y = top - 22 - 148 - 14
    for t, xx, al in (("", x + 10, "l"), ("Anterior", x + 150, "r"), ("Atual", x + w - 10, "r")):
        p.text(xx, y, t, 7, True, "muted", al)
    p.hline(x + 8, x + w - 8, y - 5, width=0.8)
    for name, a_val, b_val, a_cls, b_cls in (
            ("Endomorfia", _val(prev, lambda r: r.endomorphy), cur.endomorphy, _val(prev, lambda r: r.endomorphy_class), cur.endomorphy_class),
            ("Mesomorfia", _val(prev, lambda r: r.mesomorphy), cur.mesomorphy, _val(prev, lambda r: r.mesomorphy_class), cur.mesomorphy_class),
            ("Ectomorfia", _val(prev, lambda r: r.ectomorphy), cur.ectomorphy, _val(prev, lambda r: r.ectomorphy_class), cur.ectomorphy_class)):
        y -= 20
        p.text(x + 10, y, name, 7.5)
        p.text(x + 150, y, f"{fmt(a_val, 1)}  {CLASS_PT.get(a_cls, '')}".strip(), 7.5, False, "muted", "r")
        p.text(x + w - 10, y, f"{fmt(b_val, 1)}  {CLASS_PT.get(b_cls, '')}".strip(), 8, True, "text", "r")
        p.hline(x + 8, x + w - 8, y - 5)


CORMIC_PT = {"short_trunk": "Tronco curto em relação aos membros inferiores",
             "proportional": "Tronco e membros inferiores proporcionais",
             "long_trunk": "Tronco comprido em relação aos membros inferiores"}
SPAN_PT = {"smaller": "Envergadura menor que a estatura", "equal": "Envergadura igual à estatura",
           "greater": "Envergadura maior que a estatura"}
ROBUST_PT = {"low": "Baixo", "medium": "Médio", "high": "Elevado"}


def _proportions(p: Painter, top: float, patient: Patient, prev: Optional[Results], cur: Results) -> float:
    """Faixa com índice córmico, envergadura/estatura e robustez. Só aparece se houver algum dado; devolve a altura usada."""
    items = [
        ("Índice córmico", lambda r: r.cormic_index, CORMIC_PT.get(cur.cormic_class, ""), 1),
        ("Envergadura / estatura", lambda r: r.arm_span_index, SPAN_PT.get(cur.arm_span_class, ""), 1),
        ("Índice de robustez", lambda r: r.robustness_index, ROBUST_PT.get(cur.robustness_class, ""), 1),
    ]
    if all(g(cur) is None for _, g, _, _ in items):
        return 0.0
    h = 44.0
    p.card(M, top, CW, h)
    w = CW / 3
    for i, (label, g, text, nd) in enumerate(items):
        x = M + i * w + 12
        if g(cur) is None:
            continue
        p.text(x, top - 14, label, 7, False, "muted")
        p.text(x, top - 28, fmt(g(cur), nd), 12, True)
        vw = p.c.stringWidth(fmt(g(cur), nd), "Helvetica-Bold", 12)
        p.fit(x + vw + 6, top - 27, text, w - vw - 26, 7.5)
        a = _val(prev, g)
        if a is not None:
            p.text(x, top - 38, f"Anterior: {fmt(a, nd)}", 6.5, False, "muted")
    return h


def _goal(p: Painter, top: float, cur: Results) -> float:
    h = 40.0
    c = p.c
    c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["border"]); c.setLineWidth(0.8)
    c.roundRect(M, top - h, CW, h, 6, fill=1, stroke=1)
    p.text(M + 12, top - 15, "Meta sugerida", 8, True, "accent")
    if cur.target_body_mass is None:
        p.text(M + 12, top - 29, "Meta indisponível: faltam medidas para calcular a gordura corporal.", 8, False, "muted")
        return top - h
    p.text(M + 12, top - 29,
           f"Para {fmt(cur.target_fat_pct, 0)}% de gordura: massa gorda de {fmt(cur.fat_mass)} kg para {fmt(cur.target_fat_mass)} kg, "
           f"massa corporal alvo de {fmt(cur.target_body_mass)} kg ({fmt(cur.fat_to_lose)} kg de gordura a reduzir).", 8)
    return top - h


def _footer(p: Painter, settings: Settings):
    p.hline(M, W - M, M + 24, width=0.6)
    pro = "  |  ".join(s for s in (settings.professional_name, settings.professional_registry,
                                   settings.professional_contact) if s)
    if pro:
        p.fit(M, M + 12, pro, CW, 7.5, True)
    p.fit(M, M + 2, CREDIT, CW, 6.5, color="muted")


# ---------------------------------------------------------------- API
def build_report(path: Path | str, patient: Patient, current: HistoryEntry, previous: Optional[HistoryEntry],
                 settings: Settings, initial: Optional[HistoryEntry] = None) -> Path:
    """Gera o PDF de uma avaliação comparada com `previous` (qualquer avaliação anterior; None na primeira)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prev_res = previous.results if previous else None
    cur = current.results
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Avaliação antropométrica - {patient.name}")
    c.setAuthor(settings.professional_name or "Antropo")
    p = Painter(c, settings.colors())
    _header(p, patient, current, previous, settings)
    top = H - M - 68
    top = _kpis(p, top, patient, prev_res, cur) - GAP
    half = (CW - GAP) / 2
    row_h = 200.0
    _composition(p, M, top, half, row_h, prev_res, cur)
    _fat_card(p, M + half + GAP, top, half, row_h, patient, prev_res, cur)
    top -= row_h + GAP
    row_h = 255.0
    _muscle_card(p, M, top, half, row_h, patient, prev_res, cur)
    _soma_card(p, M + half + GAP, top, half, row_h, prev_res, cur)
    top -= row_h + GAP
    used = _proportions(p, top, patient, prev_res, cur)
    if used:
        top -= used + GAP
    _goal(p, top, cur)
    _footer(p, settings)
    c.showPage()
    if settings.report_summary_page and previous is not None:      # página 2: resumo da evolução
        from .summary import draw_summary_page
        draw_summary_page(p, patient, current, previous, initial, settings)
        c.showPage()
    c.save()
    return path
