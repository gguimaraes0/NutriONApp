"""Relatório para o PACIENTE: visual, em linguagem simples e só com números fáceis de entender.

Mostra do que o corpo é feito (100 quadradinhos), onde o paciente está em relação à faixa ideal
(medidores coloridos), o que mudou (setas), a evolução ao longo do tempo e a meta.
Não traz somatotipo, escores Z, dobras cutâneas nem outros termos técnicos (isso fica no relatório do profissional).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

from ..calc import Results
from ..db import Patient
from ..services import HistoryEntry, age_at
from ..settings import Settings
from .pdf import CW, GAP, H, M, W, Painter, fmt, fmt_date, safe_filename

GREEN, AMBER, ORANGE, RED = HexColor("#4E9F6E"), HexColor("#E0A83A"), HexColor("#E07B4F"), HexColor("#C9473D")
GREY, LIGHT = HexColor("#8A8078"), HexColor("#ECE6DF")
HALF = (CW - GAP) / 2


def patient_filename(patient: Patient, current: HistoryEntry) -> str:
    return safe_filename(f"{patient.name} - Av{current.number} - paciente - {current.assessment.date.isoformat()}") + ".pdf"


# ---------------------------------------------------------------- textos (sem PDF: fáceis de testar)
def _signed(v: float, nd: int = 1) -> str:
    r = round(v, nd)
    s = f"{abs(r):.{nd}f}".replace(".", ",")
    return s if r == 0 else ("+" if r > 0 else "−") + s


def fat_verdict(res: Results) -> Optional[str]:
    if res.fat_pct is None or not res.fat_pct_reference:
        return None
    lo, hi = res.fat_pct_reference
    return "abaixo" if res.fat_pct < lo else "acima" if res.fat_pct > hi else "dentro"


def friendly_messages(cur: Results, prev: Optional[Results], first: Optional[Results] = None) -> List[str]:
    """Frases curtas e positivas sobre a avaliação (no máximo 5)."""
    out: List[str] = []
    if prev is None:
        out.append("Esta é a sua primeira avaliação: ela é o seu ponto de partida. "
                   "Nas próximas, você verá aqui o que mudou.")
    else:
        mp, mc = prev.measures["mass"].final, cur.measures["mass"].final
        if None not in (prev.fat_mass, cur.fat_mass, prev.muscle_mass, cur.muscle_mass):
            fat, mus = cur.fat_mass - prev.fat_mass, cur.muscle_mass - prev.muscle_mass
            if fat <= -0.3 and mus >= -0.3:
                out.append(f"Ótima notícia: você perdeu {fmt(abs(fat))} kg de gordura e manteve a sua massa muscular.")
            elif fat <= -0.3:
                out.append(f"Você perdeu {fmt(abs(fat))} kg de gordura. Parte da perda foi de músculo "
                           f"({fmt(abs(mus))} kg): vamos cuidar para preservá-lo.")
            elif mus >= 0.3 and fat < 0.3:
                out.append(f"Seus músculos aumentaram {fmt(mus)} kg, sem ganho de gordura. Continue assim!")
            elif mus >= 0.3:
                out.append(f"Você ganhou {fmt(mus)} kg de músculo e {fmt(fat)} kg de gordura.")
            elif fat >= 0.3:
                out.append(f"A gordura corporal subiu {fmt(fat)} kg desde a última avaliação. Vamos ajustar o plano juntos.")
            else:
                out.append("Sua composição corporal ficou estável desde a última avaliação.")
        elif None not in (mp, mc):
            out.append(f"Seu peso {'subiu' if mc > mp else 'caiu'} {fmt(abs(mc - mp))} kg desde a última avaliação.")
        wp, wc = prev.measures["waist"].final, cur.measures["waist"].final
        if None not in (wp, wc) and abs(wc - wp) >= 0.5:
            if wc < wp:
                out.append(f"Sua cintura diminuiu {fmt(wp - wc, 0)} cm: isso é bom para a saúde do coração e do metabolismo.")
            else:
                out.append(f"Sua cintura aumentou {fmt(wc - wp, 0)} cm. Vale ficarmos de olho nisso.")
    if first is not None:                              # balanço desde a primeira avaliação
        m0, m1 = first.measures["mass"].final, cur.measures["mass"].final
        parts = []
        if None not in (m0, m1) and abs(m1 - m0) >= 0.1:
            parts.append(f"{_signed(m1 - m0)} kg de peso")
        if first.fat_pct is not None and cur.fat_pct is not None and abs(cur.fat_pct - first.fat_pct) >= 0.001:
            dd = (cur.fat_pct - first.fat_pct) * 100
            unit = "ponto percentual" if fmt(abs(dd)) == "1,0" else "pontos percentuais"
            parts.append(f"{_signed(dd)} {unit} de gordura")
        if parts:
            out.append("Desde a sua primeira avaliação: " + " e ".join(parts) + ".")
    v = fat_verdict(cur)
    if v:
        lo, hi = cur.fat_pct_reference
        out.append(f"Sua gordura corporal ({fmt(cur.fat_pct, 1, True)}%) está {v} da faixa de referência "
                   f"({fmt(lo, 0, True)}% a {fmt(hi, 0, True)}%).")
    if cur.target_body_mass is not None and cur.fat_to_lose is not None:
        if cur.fat_to_lose > 0.05:
            out.append(f"Para chegar à sua meta, faltam cerca de {fmt(cur.fat_to_lose)} kg de gordura.")
        else:
            out.append("Você já alcançou a sua meta de gordura corporal. Parabéns!")
    return out[:5]


# ---------------------------------------------------------------- desenho
def _arrow(c, cx: float, cy: float, size: float, up: Optional[bool], color) -> None:
    c.setFillColor(color)
    c.setStrokeColor(color)
    if up is None:                                   # estável: traço
        c.rect(cx - size, cy - 1.5, 2 * size, 3, fill=1, stroke=0)
        return
    pts = [(cx - size, cy - size * 0.7), (cx + size, cy - size * 0.7), (cx, cy + size * 0.8)] if up else \
          [(cx - size, cy + size * 0.7), (cx + size, cy + size * 0.7), (cx, cy - size * 0.8)]
    path = c.beginPath()
    path.moveTo(*pts[0]); path.lineTo(*pts[1]); path.lineTo(*pts[2]); path.close()
    c.drawPath(path, fill=1, stroke=0)


def _header(p: Painter, patient: Patient, cur: HistoryEntry, settings: Settings) -> None:
    top = H - M
    p.text(M, top - 8, "SEU RELATÓRIO DE AVALIAÇÃO CORPORAL", 7.5, True, "accent")
    p.fit(M, top - 32, patient.name, CW - 150, 22, True)
    age = int(age_at(patient.birth_date, cur.assessment.date))
    p.text(M, top - 47, f"Avaliação de {fmt_date(cur.assessment.date)}   |   {age} anos", 8, False, "muted")
    logo = Path(settings.logo_path) if settings.logo_path else None
    if logo and logo.is_file():
        try:
            img = ImageReader(str(logo))
            iw, ih = img.getSize()
            s = min(130 / iw, 44 / ih)
            p.c.drawImage(img, W - M - iw * s, top - 44, iw * s, ih * s, mask="auto")
        except Exception:
            pass
    p.hline(M, W - M, top - 56, "accent", 2)


def _waffle_card(p: Painter, x: float, top: float, h: float, cur: Results) -> None:
    c = p.c
    p.card(x, top, HALF, h)
    p.text(x + 14, top - 18, "Do que o seu corpo é feito", 9.5, True, "accent")
    fat = cur.fat_pct
    n_fat = None if fat is None else max(0, min(100, round(fat * 100)))
    cell, gap = 11.5, 2.0
    ox, oy = x + 16, top - 36 - 10 * (cell + gap)
    for i in range(100):
        r, col = divmod(i, 10)
        is_fat = n_fat is not None and i < n_fat
        c.setFillColor(p.col["accent"] if is_fat else (LIGHT if n_fat is not None else LIGHT))
        c.roundRect(ox + col * (cell + gap), oy + r * (cell + gap), cell, cell, 2.5, fill=1, stroke=0)
    lx = ox + 10 * (cell + gap) + 14
    lw = x + HALF - 12 - lx
    if fat is None:
        p.text(lx, top - 60, "Faltam medidas para calcular", 8, False, "muted")
        p.text(lx, top - 72, "a gordura corporal.", 8, False, "muted")
    else:
        for k, (name, pct, kg, colr, note) in enumerate((
                ("Gordura", fat, cur.fat_mass, p.col["accent"], ""),
                ("Massa magra", 1 - fat, cur.lean_mass, HexColor("#CFC6BC"),
                 "músculos, ossos, órgãos e água"))):
            by = top - 56 - k * 62
            c.setFillColor(colr); c.roundRect(lx, by - 1, 9, 9, 2, fill=1, stroke=0)
            p.text(lx + 15, by, name, 8.5, True)
            p.text(lx + 15, by - 15, f"{fmt(pct, 0, True)}%", 15, True, "accent" if k == 0 else "text")
            p.text(lx + 15, by - 27, f"{fmt(kg)} kg", 8, False, "muted")
            if note:
                for j, ln in enumerate(simpleSplit(note, "Helvetica", 6.5, lw - 15)):
                    p.text(lx + 15, by - 37 - 8 * j, ln, 6.5, False, "muted")
    p.text(ox, oy - 9, "Cada quadradinho = 1% do seu corpo", 6.5, False, "muted")
    p.hline(x + 12, x + HALF - 12, oy - 15)
    mass = cur.measures["mass"].final
    p.text(x + 14, oy - 31, "Seu peso", 8, False, "muted")
    p.text(x + 14, oy - 49, f"{fmt(mass)} kg", 18, True)
    h_cm = cur.measures["height"].final if "height" in cur.measures else None
    if h_cm:
        p.text(x + HALF - 14, oy - 31, "Sua altura", 8, False, "muted", "r")
        p.text(x + HALF - 14, oy - 49, f"{fmt(h_cm, 0)} cm", 18, True, "text", "r")


def _gauge(p: Painter, x: float, top: float, w: float, title: str, value: Optional[float], value_text: str,
           zones: Sequence[Tuple[float, float, object, str]], verdict: str, verdict_color, note: str = "") -> None:
    c = p.c
    p.text(x, top - 8, title, 8.5, True)
    p.text(x + w, top - 8, value_text, 11, True, "accent", "r")
    a0, a1 = zones[0][0], zones[-1][1]
    pos = lambda v: x + (min(max(v, a0), a1) - a0) / (a1 - a0) * w
    by = top - 36
    for lo, hi, colr, label in zones:
        c.setFillColor(colr)
        c.rect(pos(lo), by, pos(hi) - pos(lo) - 1, 9, fill=1, stroke=0)
        p.text((pos(lo) + pos(hi)) / 2, by - 9, label, 6.2, False, "muted", "c")
    if value is not None:
        mx = pos(value)
        c.setFillColor(HexColor("#FFFFFF")); c.setStrokeColor(p.col["text"]); c.setLineWidth(1.6)
        c.circle(mx, by + 4.5, 6, fill=1, stroke=1)
    p.text(x, by - 22, verdict, 7.5, True, verdict_color)
    if note:
        p.text(x + w, by - 22, note, 6.5, False, "muted", "r")


def _gauges_card(p: Painter, x: float, top: float, h: float, cur: Results) -> None:
    p.card(x, top, HALF, h)
    p.text(x + 14, top - 18, "Como você está", 9.5, True, "accent")
    gx, gw = x + 16, HALF - 32
    y = top - 28
    # gordura corporal
    v = fat_verdict(cur)
    if cur.fat_pct is not None and cur.fat_pct_reference:
        lo, hi = cur.fat_pct_reference
        a0 = max(0.0, lo - 0.07)
        zones = [(a0, lo, AMBER, "Abaixo"), (lo, hi, GREEN, "Ideal"), (hi, hi + 0.08, ORANGE, "Acima"),
                 (hi + 0.08, hi + 0.2, RED, "Alto")]
        txt = {"abaixo": ("Abaixo da faixa de referência", AMBER), "dentro": ("Dentro da faixa de referência", GREEN),
               "acima": ("Acima da faixa de referência", ORANGE)}[v]
        _gauge(p, gx, y, gw, "Gordura corporal", cur.fat_pct, f"{fmt(cur.fat_pct, 1, True)}%", zones, *txt,
               note=f"referência: {fmt(lo, 0, True)}% a {fmt(hi, 0, True)}%")
    y -= 72
    # IMC
    if cur.bmi is not None:
        b = cur.bmi
        zones = [(15, 18.5, AMBER, "Abaixo"), (18.5, 25, GREEN, "Ideal"), (25, 30, ORANGE, "Acima"), (30, 40, RED, "Alto")]
        txt = ("Peso abaixo do ideal", AMBER) if b < 18.5 else ("Peso na faixa ideal", GREEN) if b < 25 else \
              ("Peso acima do ideal", ORANGE) if b < 30 else ("Peso bem acima do ideal", RED)
        _gauge(p, gx, y, gw, "Peso para a altura (IMC)", b, fmt(b), zones, *txt, note="ideal: 18,5 a 24,9")
    y -= 72
    # cintura ÷ altura
    r = cur.waist_height_ratio
    if r is not None:
        zones = [(0.35, 0.5, GREEN, "Ideal"), (0.5, 0.6, ORANGE, "Atenção"), (0.6, 0.7, RED, "Alto")]
        txt = ("Cintura abaixo da metade da altura", GREEN) if r < 0.5 else \
              ("Cintura entre 50% e 60% da altura", ORANGE) if r < 0.6 else ("Cintura acima de 60% da altura", RED)
        _gauge(p, gx, y, gw, "Cintura em relação à altura", r, fmt(r, 2), zones, *txt, note="ideal: menos de 0,50")


def _change_cards(p: Painter, top: float, patient: Patient, cur: Results, prev: Optional[Results]) -> float:
    from ..calc import references
    h_cm = cur.measures["height"].final
    refs = {}
    if h_cm:
        lo, hi = 18.5 * (h_cm / 100) ** 2, 24.9 * (h_cm / 100) ** 2
        refs["Peso"] = f"peso saudável: {fmt(lo, 0)} a {fmt(hi, 0)} kg"
        refs["Cintura"] = f"ideal: menos de {fmt(h_cm / 2, 0)} cm"
    lo, hi = references.muscle_mass_reference(patient.sex)
    refs["Músculos"] = f"referência: {fmt(lo)} a {fmt(hi)} kg"
    if cur.fat_pct is not None:
        refs["Gordura"] = f"{fmt(cur.fat_pct, 1, True)}% do seu corpo"
    items = []   # (título, atual, anterior, unidade, casas, bom_se: 'down'|'up'|None)
    items.append(("Peso", cur.measures["mass"].final, None if prev is None else prev.measures["mass"].final, "kg", 1, None))
    items.append(("Gordura", cur.fat_mass, None if prev is None else prev.fat_mass, "kg", 1, "down"))
    items.append(("Músculos", cur.muscle_mass, None if prev is None else prev.muscle_mass, "kg", 1, "up"))
    items.append(("Cintura", cur.measures["waist"].final, None if prev is None else prev.measures["waist"].final, "cm", 0, "down"))
    items = [i for i in items if i[1] is not None]
    h, n = 94.0, len(items)
    w = (CW - (n - 1) * GAP) / n
    for k, (title, now, before, unit, nd, good) in enumerate(items):
        x = M + k * (w + GAP)
        p.card(x, top, w, h)
        p.text(x + 12, top - 17, title, 8.5, True, "muted")
        if before is None:
            p.text(x + 12, top - 46, f"{fmt(now, nd)} {unit}", 17, True)
            p.text(x + 12, top - 64, "ponto de partida", 7.5, False, "muted")
        else:
            d = now - before
            tol = 0.5 if unit == "cm" else 0.2
            stable = abs(d) < tol
            up = None if stable else d > 0
            colr = GREY if stable else p.col["accent"] if good is None else (GREEN if (d < 0) == (good == "down") else AMBER)
            _arrow(p.c, x + 20, top - 42, 7, up, colr)
            p.text(x + 34, top - 48, "estável" if stable else f"{_signed(d, nd)} {unit}", 15 if not stable else 13, True,
                   colr if not stable else "muted")
            p.text(x + 12, top - 64, f"de {fmt(before, nd)} para {fmt(now, nd)} {unit}", 7.5, False, "muted")
        if title in refs:
            p.fit(x + 12, top - 80, refs[title], w - 20, 6.8, False, "muted")
    return top - h


def _evolution(p: Painter, top: float, entries: List[HistoryEntry]) -> float:
    series = []
    getters = (("Peso (kg)", lambda r: r.measures["mass"].final, 1),
               ("Gordura corporal (%)", lambda r: None if r.fat_pct is None else r.fat_pct * 100, 1),
               ("Cintura (cm)", lambda r: r.measures["waist"].final, 0))
    for title, fn, nd in getters:
        pts = [(e.assessment.date, fn(e.results)) for e in entries]
        pts = [(d, v) for d, v in pts if v is not None]
        if len(pts) >= 2:
            series.append((title, pts, nd))
    if not series:
        return top
    h, n = 108.0, len(series)
    w = (CW - (n - 1) * GAP) / n
    c = p.c
    for k, (title, pts, nd) in enumerate(series):
        x = M + k * (w + GAP)
        p.card(x, top, w, h)
        p.text(x + 12, top - 16, title, 8.5, True, "accent")
        vals = [v for _, v in pts]
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1.0
        px0, px1 = x + 22, x + w - 22
        py0, py1 = top - h + 28, top - 46
        xs = [px0 + (px1 - px0) * i / (len(pts) - 1) for i in range(len(pts))]
        ys = [py0 + (py1 - py0) * (v - lo) / span if hi != lo else (py0 + py1) / 2 for v in vals]
        c.setStrokeColor(p.col["accent"]); c.setLineWidth(1.8)
        path = c.beginPath(); path.moveTo(xs[0], ys[0])
        for xx, yy in zip(xs[1:], ys[1:]):
            path.lineTo(xx, yy)
        c.drawPath(path, fill=0, stroke=1)
        for i, (xx, yy) in enumerate(zip(xs, ys)):
            last = i == len(pts) - 1
            c.setFillColor(p.col["accent"] if last else HexColor("#FFFFFF")); c.setStrokeColor(p.col["accent"])
            c.circle(xx, yy, 3.4 if last else 2.6, fill=1, stroke=1)
            p.text(xx, yy + 7, fmt(vals[i], nd), 7, last, "text" if last else "muted", "c")
            p.text(xx, top - h + 12, pts[i][0].strftime("%d/%m"), 6.5, False, "muted", "c")
    return top - h


def _goal_card(p: Painter, top: float, cur: Results, first: Optional[Results]) -> float:
    mass = cur.measures["mass"].final
    if cur.target_body_mass is None or mass is None:
        return top
    h = 66.0
    p.card(M, top, CW, h)
    p.text(M + 14, top - 17, "Sua meta", 9.5, True, "accent")
    reached = (cur.fat_to_lose or 0) <= 0.05
    msg = ("Meta alcançada! Parabéns!" if reached else
           f"Faltam cerca de {fmt(cur.fat_to_lose)} kg de gordura para chegar a {fmt(cur.target_fat_pct, 0)}% de gordura")
    p.text(M + CW - 14, top - 17, msg, 8.5, True, "text", "r")
    f_mass = first.measures["mass"].final if first else None
    start = max(mass, f_mass if f_mass is not None else mass)
    target = cur.target_body_mass
    prog = 1.0 if reached else ((start - mass) / (start - target) if start > target else 0.0)
    prog = min(max(prog, 0.0), 1.0)
    bx, bw, by = M + 14, CW - 28, top - 42
    p.c.setFillColor(LIGHT); p.c.roundRect(bx, by, bw, 11, 5.5, fill=1, stroke=0)
    if prog > 0.01:
        p.c.setFillColor(GREEN if reached else p.col["accent"]); p.c.roundRect(bx, by, max(11, bw * prog), 11, 5.5, fill=1, stroke=0)
    p.text(bx, by - 11, f"Início: {fmt(start)} kg", 6.8, False, "muted")
    p.text(bx + bw, by - 11, f"Peso-alvo: {fmt(target)} kg", 6.8, True, "muted", "r")
    if 0.12 < prog < 0.88:
        p.text(bx + bw * prog, by - 11, f"Agora: {fmt(mass)} kg", 6.8, True, "accent", "c")
    return top - h


def _messages_card(p: Painter, top: float, lines: List[str]) -> float:
    if not lines:
        return top
    inner = CW - 44
    wrapped = [simpleSplit(t, "Helvetica", 9, inner) for t in lines]
    h = 32 + sum(len(w) * 12.5 + 5 for w in wrapped)
    c = p.c
    c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["border"]); c.setLineWidth(0.8)
    c.roundRect(M, top - h, CW, h, 6, fill=1, stroke=1)
    p.text(M + 14, top - 18, "Em resumo", 9.5, True, "accent")
    y = top - 36
    for w in wrapped:
        p.text(M + 16, y, "•", 9, True, "accent")
        for ln in w:
            p.text(M + 28, y, ln, 9)
            y -= 12.5
        y -= 5
    return top - h


def _footer(p: Painter, settings: Settings) -> None:
    p.hline(M, W - M, M + 24, width=0.6)
    pro = "  |  ".join(s for s in (settings.professional_name, settings.professional_registry,
                                   settings.professional_contact) if s)
    if pro:
        p.fit(M, M + 12, pro, CW, 7.5, True)
    p.fit(M, M + 2, "Este resumo foi feito para você acompanhar sua evolução. Tire suas dúvidas com seu profissional.",
          CW, 6.5, color="muted")


# ---------------------------------------------------------------- página 2: o corpo com as medidas
def _mirror(right: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    return right + [(-x, y) for x, y in reversed(right)]


_BODY_RIGHT = [(0.018, 0.895), (0.022, 0.862), (0.105, 0.842), (0.118, 0.80), (0.095, 0.76), (0.085, 0.66),
               (0.074, 0.60), (0.092, 0.53), (0.100, 0.48), (0.096, 0.40), (0.085, 0.30), (0.076, 0.22),
               (0.062, 0.12), (0.050, 0.045), (0.068, 0.012), (0.016, 0.012), (0.020, 0.05), (0.026, 0.12),
               (0.030, 0.24), (0.028, 0.33), (0.022, 0.44), (0.0, 0.47)]
_ARM_RIGHT = [(0.112, 0.838), (0.150, 0.822), (0.186, 0.68), (0.202, 0.56), (0.208, 0.50), (0.186, 0.494),
              (0.170, 0.55), (0.150, 0.66), (0.120, 0.76), (0.104, 0.78)]


def _smooth(pts: List[Tuple[float, float]], rounds: int = 2) -> List[Tuple[float, float]]:
    for _ in range(rounds):
        out = []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]),
                    (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        pts = out
    return pts


def circumferences(cur: Results, prev: Optional[Results]):
    """(rótulo, atual, anterior, bom_se) das medidas em centímetros que aparecem no desenho do corpo."""
    spec = (("Braço", "arm_relaxed", None), ("Cintura", "waist", "down"), ("Quadril", "hip", "down"),
            ("Coxa", "thigh", None), ("Panturrilha", "calf", None))
    out = {}
    for label, key, good in spec:
        v = cur.measures[key].final
        if v is not None:
            out[key] = (label, v, None if prev is None else prev.measures[key].final, good)
    return out


def _guidance_lines(a) -> List[str]:
    return simpleSplit(a.guidance.strip(), "Helvetica", 9.5, CW - 28) if a.guidance.strip() else []


def _guidance_height(a) -> float:
    lines = _guidance_lines(a)
    if not lines and not a.next_visit:
        return 0.0
    return 34 + len(lines[:14]) * 13 + (22 if a.next_visit else 0)


def _guidance_card(p: Painter, x_unused: float, a, h: float) -> None:
    top = M + 34 + h
    c = p.c
    c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["border"]); c.setLineWidth(0.8)
    c.roundRect(M, top - h, CW, h, 6, fill=1, stroke=1)
    p.text(M + 14, top - 18, "Orientações do seu profissional", 9.5, True, "accent")
    y = top - 36
    for ln in _guidance_lines(a)[:14]:
        p.text(M + 14, y, ln, 9.5)
        y -= 13
    if a.next_visit:
        p.text(M + 14, y - 4, f"Próximo retorno: {fmt_date(a.next_visit)}", 9.5, True, "accent")


def _body_page(p: Painter, patient: Patient, current: HistoryEntry, cur: Results, prev: Optional[Results],
               settings: Settings) -> None:
    c = p.c
    top = H - M
    p.text(M, top - 8, "SUAS MEDIDAS E ORIENTAÇÕES", 7.5, True, "accent")
    p.fit(M, top - 32, patient.name, CW - 150, 22, True)
    p.text(M, top - 47, f"Avaliação de {fmt_date(current.assessment.date)}", 8, False, "muted")
    p.hline(M, W - M, top - 56, "accent", 2)
    a = current.assessment
    gh = _guidance_height(a)
    y0 = M + 58 + (gh + 14 if gh else 0)
    data = circumferences(cur, prev)
    hf = max(300.0, min(580.0, (top - 76 - y0) / 0.985))
    if gh:
        _guidance_card(p, M + 34 - 6 + 0, a, gh)
    cx = W / 2
    pt = lambda u, v: (cx + u * hf, y0 + v * hf)

    def poly(points, fill, stroke):
        path = c.beginPath()
        sm = _smooth(points)
        path.moveTo(*pt(*sm[0]))
        for u, v in sm[1:]:
            path.lineTo(*pt(u, v))
        path.close()
        c.setFillColor(fill); c.setStrokeColor(stroke); c.setLineWidth(1.2)
        c.drawPath(path, fill=1, stroke=1)

    show_body = len(data) >= 3
    if show_body:
        poly(_ARM_RIGHT, p.col["accent_soft"], p.col["muted"])
        poly([(-u, v) for u, v in _ARM_RIGHT], p.col["accent_soft"], p.col["muted"])
        poly(_mirror(_BODY_RIGHT), p.col["accent_soft"], p.col["muted"])
        c.setFillColor(p.col["accent_soft"]); c.setStrokeColor(p.col["muted"]); c.setLineWidth(1.2)
        hx, hy = pt(0, 0.935)
        c.circle(hx, hy, 0.046 * hf, fill=1, stroke=1)

    # chave: (lado, altura no corpo, x do ponto no corpo)
    place = {"arm_relaxed": ("R", 0.700, 0.166), "waist": ("L", 0.600, -0.074), "hip": ("R", 0.515, 0.098),
             "thigh": ("L", 0.380, -0.088), "calf": ("R", 0.200, 0.074)}
    bw, bh = 138.0, 62.0
    for key, (label, now, before, good) in (data.items() if show_body else ()):
        side, v, u = place[key]
        ax, ay = pt(u, v)
        bx = M + 6 if side == "L" else W - M - 6 - bw
        by = ay
        ex = bx + bw if side == "L" else bx
        c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.8); c.setDash(2, 2)
        c.line(ax, ay, ex, ay); c.setDash()
        c.setFillColor(p.col["accent"]); c.circle(ax, ay, 3.2, fill=1, stroke=0)
        p.card(bx, by + bh / 2, bw, bh)
        p.text(bx + 12, by + bh / 2 - 17, label, 8.5, True, "muted")
        p.text(bx + 12, by + bh / 2 - 38, f"{fmt(now)} cm", 16, True)
        if before is not None:
            d = now - before
            if abs(d) < 0.5:
                _arrow(c, bx + 17, by + bh / 2 - 53, 4, None, GREY)
                p.text(bx + 28, by + bh / 2 - 56, "igual à última vez", 7.5, False, "muted")
            else:
                colr = p.col["accent"] if good is None else (GREEN if (d < 0) == (good == "down") else AMBER)
                _arrow(c, bx + 17, by + bh / 2 - 53, 4.5, d > 0, colr)
                p.text(bx + 28, by + bh / 2 - 56, f"{_signed(d)} cm desde a última", 7.5, True, colr)
        else:
            p.text(bx + 12, by + bh / 2 - 56, "ponto de partida", 7.5, False, "muted")
    if show_body:
        p.text(cx, y0 - 16, "Medidas de circunferência em centímetros (cm).", 7.5, False, "muted", "c")
    _footer(p, settings)


# ---------------------------------------------------------------- API
def build_patient_report(path: Path | str, patient: Patient, current: HistoryEntry, previous: Optional[HistoryEntry],
                         settings: Settings, history: Optional[Sequence[HistoryEntry]] = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cur = current.results
    prev = previous.results if previous else None
    entries = [e for e in (history or []) if e.assessment.date <= current.assessment.date][-8:]
    first = entries[0].results if entries and entries[0] is not current else None
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Relatório - {patient.name}")
    c.setAuthor(settings.professional_name or "NutriHR")
    p = Painter(c, settings.colors())
    _header(p, patient, current, settings)
    top = H - M - 70
    row_h = 238.0
    _waffle_card(p, M, top, row_h, cur)
    _gauges_card(p, M + HALF + GAP, top, row_h, cur)
    top -= row_h + GAP
    top = _change_cards(p, top, patient, cur, prev) - GAP
    if len(entries) >= 2:
        top = _evolution(p, top, entries) - GAP
    top = _goal_card(p, top, cur, first) - GAP
    _messages_card(p, top, friendly_messages(cur, prev, first))
    _footer(p, settings)
    c.showPage()
    a = current.assessment
    if len(circumferences(cur, prev)) >= 3 or a.guidance or a.next_visit:      # página 2: corpo + orientações
        _body_page(p, patient, current, cur, prev, settings)
        c.showPage()
    c.save()
    return path
