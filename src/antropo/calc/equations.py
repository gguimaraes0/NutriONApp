"""Equações de % de gordura (fração: 0.20 = 20%).

Cada função recebe os valores finais das medidas (dict) e o contexto do avaliado e
devolve None quando falta alguma medida necessária. Fórmulas portadas da planilha
original de Brunno Arnaut Denser.
"""
from __future__ import annotations

from math import log10
from typing import Callable, Dict, Optional

M = "M"
F = "F"


def _g(m: dict, *keys):
    vals = [m.get(k) for k in keys]
    return None if any(v is None for v in vals) else vals


def _density_to_pct(d: float) -> float:
    return (495 / d - 450) / 100


# ---- masculino -----------------------------------------------------------
def petroski_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_iliac", "sf_calf")
    if v is None or not age or age <= 0:
        return None
    s = sum(v)
    return _density_to_pct(1.10726863 - 0.00081201 * s + 0.00000212 * s ** 2 - 0.00041761 * age)


def guedes_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_iliac", "sf_abdominal")
    return None if v is None else _density_to_pct(1.17136 - 0.06706 * log10(sum(v)))


def durnin_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_biceps", "sf_iliac")
    return None if v is None else _density_to_pct(1.1765 - 0.0744 * log10(sum(v)))


def withers_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_biceps", "sf_supraspinal", "sf_abdominal", "sf_thigh", "sf_calf")
    return None if v is None else _density_to_pct(1.0988 - 0.0004 * sum(v))


def reilly_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_abdominal", "sf_thigh", "sf_calf")
    if v is None:
        return None
    tri, abd, thigh, calf = v
    return (5.174 + 0.124 * thigh + 0.147 * abd + 0.196 * tri + 0.13 * calf) / 100


def eston_m(m, age, sex_coef, eth):
    v = _g(m, "sf_thigh", "sf_iliac")
    return None if v is None else (4.05 + 0.52 * v[0] + 0.32 * v[1]) / 100


def ripka_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_calf", "height")
    if v is None or not age or age <= 0:
        return None
    tri, sub, calf, h = v
    return (25.27 - 0.22 * age - 6.69 * (h / 100) + 0.28 * (tri + sub + calf)) / 100


# ---- feminino ------------------------------------------------------------
def petroski_f(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_iliac", "sf_calf", "mass", "height")
    if v is None or not age or age <= 0:
        return None
    s = sum(v[:4])
    mass, h = v[4], v[5]
    return _density_to_pct(1.02902361 - 0.00067159 * s + 0.00000242 * s ** 2 - 0.00026073 * age
                           - 0.00056009 * mass + 0.00054649 * h)


def guedes_f(m, age, sex_coef, eth):
    v = _g(m, "sf_subscapular", "sf_iliac", "sf_thigh")
    return None if v is None else _density_to_pct(1.1665 - 0.07063 * log10(sum(v)))


def durnin_f(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_biceps", "sf_iliac")
    return None if v is None else _density_to_pct(1.1567 - 0.0717 * log10(sum(v)))


def withers_f(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_subscapular", "sf_biceps", "sf_supraspinal", "sf_abdominal", "sf_thigh", "sf_calf")
    return None if v is None else _density_to_pct(1.20953 - 0.08294 * log10(sum(v)))


def anitelli_f(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_biceps", "sf_iliac")
    return None if v is None else (17.336 + 0.448 * sum(v)) / 100


def rech_f(m, age, sex_coef, eth):
    v = _g(m, "height", "hip", "sf_abdominal")
    if v is None:
        return None
    h, hip, abd = v
    return (32.279 + 0.436 * hip + 0.133 * abd - 30.899 * (h / 100)) / 100


def cintra_andrade_f(m, age, sex_coef, eth):
    v = _g(m, "sf_subscapular", "sf_thigh", "waist", "mass")
    if v is None:
        return None
    sub, thigh, waist, mass = v
    fat_kg = -28.33 + 10.27 * log10(sub + thigh) + 0.19 * waist + 0.31 * mass
    return fat_kg / mass


# ---- comuns --------------------------------------------------------------
def evans(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_abdominal", "sf_thigh")
    return None if v is None else (8.997 + 0.24658 * sum(v) - 6.343 * sex_coef - 1.998 * eth) / 100


def woolcott_bergman_m(m, age, sex_coef, eth):
    v = _g(m, "height", "waist")
    return None if v is None else (64 - 20 * (v[0] / v[1])) / 100


def woolcott_bergman_f(m, age, sex_coef, eth):
    v = _g(m, "height", "waist")
    return None if v is None else (76 - 20 * (v[0] / v[1])) / 100


def slaughter_m(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_calf")
    return None if v is None else (0.735 * sum(v) + 1) / 100


def slaughter_f(m, age, sex_coef, eth):
    v = _g(m, "sf_triceps", "sf_calf")
    return None if v is None else (0.61 * sum(v) + 5.1) / 100


EquationFn = Callable[[dict, float, int, int], Optional[float]]

EQUATIONS: Dict[str, Dict[str, EquationFn]] = {
    M: {"petroski": petroski_m, "guedes": guedes_m, "durnin": durnin_m, "withers": withers_m,
        "reilly": reilly_m, "eston": eston_m, "evans": evans, "woolcott_bergman": woolcott_bergman_m,
        "slaughter": slaughter_m, "ripka": ripka_m},
    F: {"petroski": petroski_f, "guedes": guedes_f, "durnin": durnin_f, "withers": withers_f,
        "anitelli": anitelli_f, "rech": rech_f, "evans": evans, "woolcott_bergman": woolcott_bergman_f,
        "slaughter": slaughter_f, "cintra_andrade": cintra_andrade_f},
}

LABELS = {"petroski": "Petroski", "guedes": "Guedes", "durnin": "Durnin", "withers": "Withers",
          "reilly": "Reilly", "eston": "Eston", "evans": "Evans", "woolcott_bergman": "Woolcot & Bergman",
          "slaughter": "Slaughter", "ripka": "Ripka", "anitelli": "Anitelli", "rech": "Rech",
          "cintra_andrade": "Cintra-Andrade"}
DEFAULT_EQUATION = "guedes"


def fat_pct_all(sex: str, measures: dict, age: float, eth: int = 0) -> Dict[str, Optional[float]]:
    sex_coef = 1 if sex == M else 0
    return {name: fn(measures, age, sex_coef, eth) for name, fn in EQUATIONS[sex].items()}
