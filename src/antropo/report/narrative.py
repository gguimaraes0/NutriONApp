"""Texto de interpretação do relatório, em linguagem simples (sem Qt/PDF: fácil de testar)."""
from __future__ import annotations

from typing import List, Optional, Tuple

from ..calc import Results
from ..services import HistoryEntry
from .pdf import fmt, fmt_date

Section = Tuple[str, List[str]]


def _pp(d: float) -> str:
    """'1,0 ponto percentual' / '2,2 pontos percentuais'."""
    txt = fmt(abs(d), 1)
    return f"{txt} {'ponto percentual' if txt == '1,0' else 'pontos percentuais'}"


def _change(label: str, a: Optional[float], b: Optional[float], nd: int, unit: str, up: str, down: str,
            same: str, tol: float, fem: bool = False) -> Optional[str]:
    if a is None or b is None:
        return None
    d = b - a
    if abs(d) < tol:
        return f"{label} {same} em {fmt(b, nd)} {unit}."
    return f"{label} {up if d > 0 else down} {fmt(abs(d), nd)} {unit} (de {fmt(a, nd)} para {fmt(b, nd)} {unit})."


def _since_previous(cur: Results, prev: Results) -> List[str]:
    out: List[str] = []
    m = _change("Sua massa corporal", prev.measures["mass"].final, cur.measures["mass"].final, 1, "kg",
                "aumentou", "diminuiu", "se manteve", 0.1)
    if m:
        out.append(m)
    if prev.fat_pct is not None and cur.fat_pct is not None:
        d = (cur.fat_pct - prev.fat_pct) * 100
        if abs(d) < 0.1:
            out.append(f"O percentual de gordura se manteve em {fmt(cur.fat_pct, 1, True)}%.")
        else:
            out.append(f"O percentual de gordura {'subiu' if d > 0 else 'caiu'} {_pp(d)} "
                       f"(de {fmt(prev.fat_pct, 1, True)}% para {fmt(cur.fat_pct, 1, True)}%).")
    for label, a, b, word in (("A massa gorda", prev.fat_mass, cur.fat_mass, ""),
                              ("A massa muscular", prev.muscle_mass, cur.muscle_mass, "")):
        s = _change(label, a, b, 1, "kg", "aumentou", "diminuiu", "se manteve", 0.1)
        if s:
            out.append(s)
    w = _change("A circunferência da cintura", prev.measures["waist"].final, cur.measures["waist"].final, 0, "cm",
                "aumentou", "diminuiu", "se manteve", 0.5)
    if w:
        out.append(w)
    # leitura combinada: de onde veio a variação de peso
    mp, mc = prev.measures["mass"].final, cur.measures["mass"].final
    if None not in (mp, mc, prev.fat_mass, cur.fat_mass, prev.muscle_mass, cur.muscle_mass) and mp - mc >= 0.5:
        fat_loss, muscle_loss = prev.fat_mass - cur.fat_mass, prev.muscle_mass - cur.muscle_mass
        if fat_loss >= 0.7 * (mp - mc) and muscle_loss <= 0.5:
            out.append("A redução de peso veio principalmente da perda de gordura, com a massa muscular preservada.")
        elif muscle_loss > 0.5:
            out.append("Parte da redução de peso veio de massa muscular. Vale conversar com seu profissional sobre "
                       "alimentação e treino para preservá-la.")
    return out


def _status(cur: Results) -> List[str]:
    out: List[str] = []
    if cur.fat_pct is not None and cur.fat_pct_reference:
        lo, hi = cur.fat_pct_reference
        pos = "abaixo da" if cur.fat_pct < lo else "acima da" if cur.fat_pct > hi else "dentro da"
        out.append(f"Seu percentual de gordura ({fmt(cur.fat_pct, 1, True)}%) está {pos} faixa de referência "
                   f"({fmt(lo, 0, True)}% a {fmt(hi, 0, True)}%).")
    if cur.target_body_mass is not None and cur.fat_to_lose is not None:
        if cur.fat_to_lose > 0.05:
            out.append(f"Para chegar à meta de {fmt(cur.target_fat_pct, 0)}% de gordura, faltam cerca de "
                       f"{fmt(cur.fat_to_lose)} kg de gordura a reduzir.")
        else:
            out.append(f"Você já está na meta de gordura definida ({fmt(cur.target_fat_pct, 0)}%).")
    return out


def _since_start(cur: Results, first: Results) -> List[str]:
    parts = []
    mp, mc = first.measures["mass"].final, cur.measures["mass"].final
    if mp is not None and mc is not None:
        parts.append(f"massa corporal {'+' if mc - mp > 0.05 else '-' if mc - mp < -0.05 else ''}{fmt(abs(mc - mp))} kg")
    if first.fat_pct is not None and cur.fat_pct is not None:
        d = (cur.fat_pct - first.fat_pct) * 100
        parts.append(f"gordura {'+' if d > 0.05 else '-' if d < -0.05 else ''}{_pp(d)}")
    if first.muscle_mass is not None and cur.muscle_mass is not None:
        d = cur.muscle_mass - first.muscle_mass
        parts.append(f"massa muscular {'+' if d > 0.05 else '-' if d < -0.05 else ''}{fmt(abs(d))} kg")
    wp, wc = first.measures["waist"].final, cur.measures["waist"].final
    if wp is not None and wc is not None:
        parts.append(f"cintura {'+' if wc - wp > 0.05 else '-' if wc - wp < -0.05 else ''}{fmt(abs(wc - wp), 0)} cm")
    return ["Variação total: " + "; ".join(parts) + "."] if parts else []


def build_narrative(current: HistoryEntry, previous: Optional[HistoryEntry],
                    initial: Optional[HistoryEntry] = None) -> List[Section]:
    """Seções (título, frases) em português simples. Vazio se não há avaliação anterior para comparar."""
    if previous is None:
        return []
    sections: List[Section] = []
    lines = _since_previous(current.results, previous.results)
    if lines:
        sections.append((f"Desde a avaliação anterior (Av.{previous.number}, {fmt_date(previous.assessment.date)})", lines))
    if initial is not None and initial.number not in (previous.number, current.number):
        lines = _since_start(current.results, initial.results)
        if lines:
            sections.append((f"Desde a primeira avaliação (Av.{initial.number}, {fmt_date(initial.assessment.date)})", lines))
    status = _status(current.results)
    if status:
        sections.append(("Onde você está agora", status))
    return sections
