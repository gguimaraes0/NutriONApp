"""Consolidação das medidas: erro técnico, 3ª medida e valor final.

Regras idênticas às da planilha original:
  erro % = (m2 - m1) / média(m1, m2)
  precisa de 3ª medida quando |erro| >= limite (1% para medidas básicas, perímetros e
  diâmetros; 5% para dobras cutâneas)
  valor final = média(m1, m2) ou, havendo 3ª medida, a mediana das três.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Mapping, Optional, Sequence

# 1% para básicas/perímetros/diâmetros, 5% para dobras
LIMIT_PCT = {
    "mass": 1, "height": 1, "sitting_height": 1, "arm_span": 1,
    "arm_relaxed": 1, "arm_flexed": 1, "waist": 1, "hip": 1, "thigh": 1, "calf": 1,
    "sf_triceps": 5, "sf_subscapular": 5, "sf_biceps": 5, "sf_iliac": 5,
    "sf_supraspinal": 5, "sf_abdominal": 5, "sf_thigh": 5, "sf_calf": 5,
    "d_humerus": 1, "d_wrist": 1, "d_femur": 1,
}
MEASURE_KEYS = tuple(LIMIT_PCT)


@dataclass(frozen=True)
class Consolidated:
    m1: Optional[float]
    m2: Optional[float]
    m3: Optional[float]
    error_pct: Optional[float]   # fração: 0.05 = 5%
    needs_third: bool
    final: Optional[float]


def _present(v) -> bool:
    return v is not None and v != 0


def consolidate(m1, m2, m3=None, limit_pct: float = 1.0) -> Consolidated:
    """Calcula erro, necessidade de 3ª medida e valor final de uma medida."""
    if not (_present(m1) and _present(m2)):
        return Consolidated(m1, m2, m3, None, False, None)
    error = (m2 - m1) / ((m1 + m2) / 2)
    needs_third = abs(error) >= limit_pct / 100
    final = median([m1, m2, m3]) if _present(m3) else (m1 + m2) / 2
    return Consolidated(m1, m2, m3, error, needs_third, final)


def consolidate_all(raw: Mapping[str, Sequence[Optional[float]]]) -> dict:
    """Consolida todas as medidas informadas. Aceita tuplas (m1, m2[, m3])."""
    out = {}
    for key in MEASURE_KEYS:
        vals = tuple(raw.get(key, ()) or ())
        vals = vals + (None,) * (3 - len(vals))
        out[key] = consolidate(vals[0], vals[1], vals[2], LIMIT_PCT[key])
    return out
