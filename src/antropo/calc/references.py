"""Tabelas de referência e classificações (portadas da planilha)."""
from __future__ import annotations

from typing import Optional, Tuple


def fat_pct_reference(sex: str, age: float) -> Tuple[float, float]:
    """Faixa de referência de % de gordura (fração). Abaixo de 18 anos usa a faixa pediátrica."""
    if age < 18:
        return (0.10, 0.20) if sex == "M" else (0.15, 0.25)
    return (0.12, 0.15) if sex == "M" else (0.22, 0.25)


def muscle_bone_reference(sex: str) -> Tuple[float, float]:
    return (2.44, 3.06) if sex == "M" else (2.04, 2.57)


def somatotype_class(value: Optional[float]) -> Optional[str]:
    """Classe de um componente: low | moderate | high | very_high."""
    if value is None:
        return None
    if value < 2.6:
        return "low"
    if value < 4.6:
        return "moderate"
    if value < 6.6:
        return "high"
    return "very_high"


def cormic_class(index: Optional[float], sex: str) -> Optional[str]:
    """Índice córmico (estatura sentada / estatura * 100)."""
    if index is None:
        return None
    lo, hi = (51, 53.1) if sex == "M" else (52, 54.1)
    return "short_trunk" if index < lo else "proportional" if index < hi else "long_trunk"


def arm_span_class(index: Optional[float]) -> Optional[str]:
    if index is None:
        return None
    return "smaller" if index < 100 else "equal" if index == 100 else "greater"


# Índice de robustez (Frisancho): (idade < limite, baixo < x, médio < y); acima = elevado
_ROB_F = [(25, 35.2, 38.7), (30, 35.7, 38.7), (35, 35.7, 39.1), (40, 36.2, 39.9), (45, 36.7, 40.3), (100, 36.7, 40.8)]
_ROB_M = [(25, 38.6, 42.2), (30, 38.6, 41.9), (35, 38.6, 42.2), (40, 39.1, 42.5), (45, 39.3, 43.1), (100, 39.6, 43.1)]


def robustness_class(index: Optional[float], sex: str, age: float) -> Optional[str]:
    """low | medium | high."""
    if index is None:
        return None
    for upper, low, mid in (_ROB_M if sex == "M" else _ROB_F):
        if age < upper:
            return "low" if index < low else "medium" if index < mid else "high"
    return None


# ---- faixas de referência exibidas no relatório (valores da planilha) -----
BMI_REFERENCE = (18.5, 24.9)          # OMS
WAIST_HEIGHT_LIMIT = 0.50             # Parikh et al., 2007


def sum6_reference(sex: str) -> Tuple[float, float]:
    """Soma de seis dobras, mm (amostra brasileira de 18 a 45 anos)."""
    return (47.8, 88.4) if sex == "M" else (72.8, 126.1)


def muscle_mass_reference(sex: str) -> Tuple[float, float]:
    """Massa muscular, kg."""
    return (29.5, 38.8) if sex == "M" else (19.1, 24.1)


LEAN_GIRTH_REFERENCE = {
    "M": {"arm": (26.2, 33.6), "thigh": (46.3, 53.4), "calf": (32.5, 37.3)},
    "F": {"arm": (19.4, 23.4), "thigh": (39.2, 46.2), "calf": (28.3, 32.7)},
}
