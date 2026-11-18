"""Relatório longitudinal em PDF: evolução ao longo de todas as avaliações (2 páginas A4).

É um relatório separado do Anterior × Atual. Funciona com qualquer número de avaliações (a planilha original
parava em 6). Página 1: variação total e composição corporal. Página 2: soma de dobras, músculo-ósseo,
perímetros, somatotipo e somatocarta.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from reportlab.lib.colors import white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..calc import Results, references
from ..db import Patient
from ..services import HistoryEntry, age_at
from ..settings import Settings
from .pdf import CW, GAP, H, M, W, Painter, _footer, fmt, fmt_date, fmt_diff, safe_filename

Getter = Callable[[Results], Optional[float]]
SERIES_COLORS = ("accent", "text", "muted")


def default_longitudinal_filename(patient: Patient, entries: Sequence[HistoryEntry]) -> str:
    return safe_filename(f"{patient.name} - Longitudinal - {entries[0].assessment.date.isoformat()} a "
                         f"{entries[-1].assessment.date.isoformat()}") + ".pdf"


# ---------------------------------------------------------------- gráficos
def _labels(entries: Sequence[HistoryEntry]) -> List[Tuple[str, str]]:
    return [(f"Av.{e.number}", e.assessment.date.strftime("%d/%m/%y")) for e in entries]


def _plot_box(x, top, w, h):
    return x + 36, x + w - 16, top - h + 30, top - 34      # px0, px1, py0 (base), py1 (topo)


def _x_labels(p: Painter, labels, xs, base_y):
    step = 1 if len(labels) <= 8 else 2 if len(labels) <= 16 else 3
    for i, ((av, d), px) in enumerate(zip(labels, xs)):
        if i % step == 0 or i == len(labels) - 1:
            p.text(px, base_y - 9, av, 6.5, True, "text", "c")
            p.text(px, base_y - 16, d, 5.5, False, "muted", "c")


def _legend(p: Painter, x_right: float, y: float, items: List[Tuple[str, str]]):
    for name, colr in reversed(items):
        tw = p.c.stringWidth(name, "Helvetica", 6.5)
        p.text(x_right, y, name, 6.5, False, "muted", "r")
        p.c.setFillColor(p.col[colr])
        p.c.rect(x_right - tw - 9, y - 0.5, 6, 6, fill=1, stroke=0)
        x_right -= tw + 16


def _line_chart(p: Painter, x, top, w, h, title, labels, series: List[Tuple[str, List[Optional[float]]]],
                nd=1, band: Optional[Tuple[float, float]] = None, limit: Optional[float] = None,
                value_labels=True):
    p.card(x, top, w, h)
    p.fit(x + 10, top - 16, title, w - 20 - (70 if len(series) > 1 else 0), 8.5, True)
    if len(series) > 1:
        _legend(p, x + w - 10, top - 16, [(n, SERIES_COLORS[i % 3]) for i, (n, _) in enumerate(series)])
    px0, px1, py0, py1 = _plot_box(x, top, w, h)
    vals = [v for _, vs in series for v in vs if v is not None] + list(band or ()) + ([limit] if limit else [])
    if not vals:
        p.text((px0 + px1) / 2, (py0 + py1) / 2, "sem dados", 8, False, "muted", "c")
        return
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.18 if hi > lo else max(abs(hi) * 0.05, 0.1)
    lo, hi = lo - pad, hi + pad
    Y = lambda v: py0 + (v - lo) / (hi - lo) * (py1 - py0)
    c = p.c
    n = len(labels)
    slot = (px1 - px0) / n
    xs = [px0 + (i + 0.5) * slot for i in range(n)]
    if band:
        c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["accent_soft"])
        c.rect(px0, Y(band[0]), px1 - px0, Y(band[1]) - Y(band[0]), fill=1, stroke=0)
        p.text(px1 - 2, Y(band[0]) + 2.5, "faixa de referência", 5.5, False, "muted", "r")
    for g in (lo + pad, (lo + hi) / 2, hi - pad):                       # linhas de grade
        p.hline(px0, px1, Y(g), width=0.4)
        p.text(px0 - 4, Y(g) - 2, fmt(g, nd), 6, False, "muted", "r")
    if limit:
        c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.7); c.setDash(3, 2)
        c.line(px0, Y(limit), px1, Y(limit)); c.setDash()
        p.text(px1 - 2, Y(limit) + 2.5, f"limite {fmt(limit, nd)}", 5.5, False, "muted", "r")
    for si, (name, vs) in enumerate(series):
        colr = SERIES_COLORS[si % 3]
        c.setStrokeColor(p.col[colr]); c.setLineWidth(1.4)
        for i in range(n - 1):
            if vs[i] is not None and vs[i + 1] is not None:
                c.line(xs[i], Y(vs[i]), xs[i + 1], Y(vs[i + 1]))
        for i, v in enumerate(vs):
            if v is None:
                continue
            c.setFillColor(p.col[colr]); c.setStrokeColor(white); c.setLineWidth(0.8)
            c.circle(xs[i], Y(v), 3, fill=1, stroke=1)
            if value_labels and n <= 8:
                above = si % 2 == 0
                p.text(xs[i], Y(v) + (6 if above else -10), fmt(v, nd), 6.5, si == 0, "text", "c")
    _x_labels(p, labels, xs, py0)


def _soma_bars(p: Painter, x, top, w, h, labels, comps: List[Tuple[str, List[Optional[float]]]]):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Somatotipo (componentes)", 8.5, True)
    _legend(p, x + w - 10, top - 16, [(n, SERIES_COLORS[i]) for i, (n, _) in enumerate(comps)])
    px0, px1, py0, py1 = _plot_box(x, top, w, h)
    vals = [v for _, vs in comps for v in vs if v is not None]
    if not vals:
        p.text((px0 + px1) / 2, (py0 + py1) / 2, "sem dados", 8, False, "muted", "c")
        return
    hi = max(max(vals) * 1.15, 1.0)
    Y = lambda v: py0 + v / hi * (py1 - py0)
    for g in (0, hi / 2, hi):
        p.hline(px0, px1, Y(g), width=0.4)
        p.text(px0 - 4, Y(g) - 2, fmt(g, 1), 6, False, "muted", "r")
    n = len(labels)
    slot = (px1 - px0) / n
    bw = min(11.0, slot / 4.5)
    xs = [px0 + (i + 0.5) * slot for i in range(n)]
    for i in range(n):
        for k, (_, vs) in enumerate(comps):
            v = vs[i]
            if v is None:
                continue
            bx = xs[i] + (k - 1) * (bw + 1) - bw / 2
            p.c.setFillColor(p.col[SERIES_COLORS[k]])
            p.c.rect(bx, py0, bw, max(Y(v) - py0, 0.5), fill=1, stroke=0)
            if n <= 6:
                p.text(bx + bw / 2, Y(v) + 2, fmt(v, 1), 5.5, False, "text", "c")
    _x_labels(p, labels, xs, py0)


def _soma_path(p: Painter, x, top, w, h, entries: Sequence[HistoryEntry]):
    """Somatocarta com a trajetória das avaliações (X = ecto - endo; Y = 2 * meso - (endo + ecto))."""
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Somatocarta (trajetória)", 8.5, True)
    bx, bw = x + 12, w - 24
    bh = h - 34 - 10
    by = top - 26 - bh
    xmin, xmax, ymin, ymax = -8.0, 8.0, -8.0, 16.0
    sx, sy = bw / (xmax - xmin), bh / (ymax - ymin)
    X = lambda v: bx + (min(max(v, xmin), xmax) - xmin) * sx
    Y = lambda v: by + (min(max(v, ymin), ymax) - ymin) * sy
    c = p.c
    c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["border"]); c.setLineWidth(0.6)
    c.rect(bx, by, bw, bh, fill=1, stroke=1)
    c.setLineWidth(0.4)
    for gx in range(-8, 9, 4):
        c.line(X(gx), by, X(gx), by + bh)
    for gy in range(-8, 17, 4):
        c.line(bx, Y(gy), bx + bw, Y(gy))
    c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.7); c.setDash(3, 3)
    c.line(X(0), by, X(0), by + bh); c.line(bx, Y(0), bx + bw, Y(0)); c.setDash()
    p.text(bx + 4, by + 4, "Endomorfia", 6.5, True, "muted")
    p.text(bx + bw - 4, by + 4, "Ectomorfia", 6.5, True, "muted", "r")
    p.text(bx + bw / 2 + 5, by + bh - 9, "Mesomorfia", 6.5, True, "muted")
    pts = [(e.number, e.results.soma_x, e.results.soma_y) for e in entries
           if e.results.soma_x is not None and e.results.soma_y is not None]
    c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.8)
    for a, b in zip(pts, pts[1:]):
        c.line(X(a[1]), Y(a[2]), X(b[1]), Y(b[2]))
    for i, (num, vx, vy) in enumerate(pts):
        colr = "accent" if i == len(pts) - 1 else "text" if i == 0 else "muted"
        c.setFillColor(p.col[colr]); c.setStrokeColor(white); c.setLineWidth(0.8)
        c.circle(X(vx), Y(vy), 5, fill=1, stroke=1)
        if len(pts) <= 12:
            p.text(X(vx), Y(vy) - 2, str(num), 5.5, True, white, "c")


def _soma_table(p: Painter, x, top, w, h, entries: Sequence[HistoryEntry]):
    p.card(x, top, w, h)
    p.text(x + 10, top - 16, "Somatotipo por avaliação", 8.5, True)
    cols = (("Av.", x + 12, "l"), ("Data", x + 44, "l"), ("Endo", x + w - 100, "r"), ("Meso", x + w - 58, "r"),
            ("Ecto", x + w - 12, "r"))
    y = top - 34
    for t, xx, al in cols:
        p.text(xx, y, t, 7, True, "muted", al)
    p.hline(x + 8, x + w - 8, y - 5, width=0.8)
    max_rows = int((h - 52) // 15)
    for e in list(entries)[-max_rows:]:
        y -= 15
        r = e.results
        for t, (_, xx, al), bold in ((f"{e.number}", cols[0], True), (fmt_date(e.assessment.date), cols[1], False),
                                     (fmt(r.endomorphy, 1), cols[2], False), (fmt(r.mesomorphy, 1), cols[3], False),
                                     (fmt(r.ectomorphy, 1), cols[4], False)):
            p.text(xx, y, t, 7.5, bold, "text", al)
        p.hline(x + 8, x + w - 8, y - 5)


# ---------------------------------------------------------------- páginas
def _header(p: Painter, patient: Patient, entries: Sequence[HistoryEntry], settings: Settings, first: bool):
    top = H - M
    p.text(M, top - 8, "RELATÓRIO LONGITUDINAL" + ("" if first else "  ·  CONTINUAÇÃO"), 7.5, True, "accent")
    p.fit(M, top - 32, patient.name, CW - 150, 22, True)
    last = entries[-1].assessment.date
    sex = "Masculino" if patient.sex == "M" else "Feminino"
    p.text(M, top - 47, f"Av.1 ({fmt_date(entries[0].assessment.date)}) a Av.{entries[-1].number} ({fmt_date(last)})"
                        f"   |   {len(entries)} avaliações   |   {sex}, {int(age_at(patient.birth_date, last))} anos",
           8, False, "muted")
    logo = Path(settings.logo_path) if settings.logo_path else None
    if logo and logo.is_file():
        try:
            img = ImageReader(str(logo))
            iw, ih = img.getSize()
            k = min(130 / iw, 44 / ih)
            p.c.drawImage(img, W - M - iw * k, top - 44, iw * k, ih * k, mask="auto")
        except Exception:
            pass
    p.hline(M, W - M, top - 56, "accent", 2)


def _totals(p: Painter, top: float, entries: Sequence[HistoryEntry]) -> float:
    h = 62.0
    w = (CW - 3 * GAP) / 4
    first, last = entries[0], entries[-1]
    items = [("Massa corporal", "kg", lambda r: r.measures["mass"].final, 1, False),
             ("% de gordura", "%", lambda r: r.fat_pct, 1, True),
             ("Massa muscular", "kg", lambda r: r.muscle_mass, 1, False),
             ("Cintura", "cm", lambda r: r.measures["waist"].final, 0, False)]
    for i, (label, unit, g, nd, pct) in enumerate(items):
        x = M + i * (w + GAP)
        p.card(x, top, w, h)
        a, b = g(first.results), g(last.results)
        d = None if a is None or b is None else b - a
        p.text(x + 10, top - 14, f"{label} (variação total)", 7, False, "muted")
        p.text(x + 10, top - 35, fmt_diff(d, nd, pct), 19, True)
        p.text(x + 10, top - 50, f"Av.1: {fmt(a, nd, pct)}  ->  Av.{last.number}: {fmt(b, nd, pct)} {unit}", 7, False, "text")
    return top - h


def build_longitudinal(path: Path | str, patient: Patient, entries: Sequence[HistoryEntry], settings: Settings) -> Path:
    """Gera o relatório longitudinal com as avaliações dadas (em ordem cronológica)."""
    if not entries:
        raise ValueError("Informe ao menos uma avaliação")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Relatório longitudinal - {patient.name}")
    c.setAuthor(settings.professional_name or "Antropo")
    p = Painter(c, settings.colors())
    labels = _labels(entries)
    res = [e.results for e in entries]
    last = res[-1]

    def col(g: Getter, scale: float = 1.0) -> List[Optional[float]]:
        return [None if g(r) is None else g(r) * scale for r in res]

    half = (CW - GAP) / 2
    ch = 194.0

    def cell(row: int, k: int) -> Tuple[float, float]:
        return M + k * (half + GAP), top0 - row * (ch + GAP)

    # ---- página 1
    _header(p, patient, entries, settings, True)
    top = H - M - 68
    top0 = _totals(p, top, entries) - GAP
    fat_ref = tuple(v * 100 for v in last.fat_pct_reference)
    charts = [
        ("Massa corporal, kg", [("Massa", col(lambda r: r.measures["mass"].final))], 1, None, None),
        ("IMC, kg/m²", [("IMC", col(lambda r: r.bmi))], 1, references.BMI_REFERENCE, None),
        ("Cintura, cm", [("Cintura", col(lambda r: r.measures["waist"].final))], 1, None, None),
        ("Razão cintura-estatura", [("Razão", col(lambda r: r.waist_height_ratio))], 2, None, references.WAIST_HEIGHT_LIMIT),
        ("Massa gorda e massa muscular, kg", [("Gorda", col(lambda r: r.fat_mass)), ("Muscular", col(lambda r: r.muscle_mass))], 1, None, None),
        ("% de gordura", [("% gordura", col(lambda r: r.fat_pct, 100))], 1, fat_ref, None),
    ]
    for i, (title, series, nd, band, limit) in enumerate(charts):
        x, y = cell(i // 2, i % 2)
        _line_chart(p, x, y, half, ch, title, labels, series, nd, band, limit)
    _footer(p, settings)
    c.showPage()

    # ---- página 2
    _header(p, patient, entries, settings, False)
    top0 = H - M - 68
    zb = (-1.0, 1.0)
    page2 = [
        ("Soma de 6 dobras, mm", [("Soma", col(lambda r: r.sum6_skinfolds))], 0, references.sum6_reference(patient.sex), None),
        ("Índice músculo-ósseo", [("Índice", col(lambda r: r.muscle_bone_index))], 2, last.muscle_bone_reference, None),
        ("Escore-z dos perímetros magros", [("Braço", col(lambda r: r.z_lean_arm_br)), ("Coxa", col(lambda r: r.z_lean_thigh_br)),
                                            ("Panturrilha", col(lambda r: r.z_lean_calf_br))], 1, zb, None),
    ]
    for i, (title, series, nd, band, limit) in enumerate(page2):
        x, y = cell(i // 2, i % 2)
        _line_chart(p, x, y, half, ch, title, labels, series, nd, band, limit, value_labels=len(series) == 1)
    x, y = cell(1, 1)
    _soma_bars(p, x, y, half, ch, labels, [("Endo", col(lambda r: r.endomorphy)), ("Meso", col(lambda r: r.mesomorphy)),
                                           ("Ecto", col(lambda r: r.ectomorphy))])
    x, y = cell(2, 0)
    _soma_path(p, x, y, half, ch, entries)
    x, y = cell(2, 1)
    _soma_table(p, x, y, half, ch, entries)
    _footer(p, settings)
    c.showPage()
    c.save()
    return path
