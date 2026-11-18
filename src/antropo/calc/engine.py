"""Motor de cálculo de uma avaliação (equivale a uma aba "Av.n" da planilha)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Dict, Mapping, Optional, Sequence

from . import equations, references
from .measures import Consolidated, consolidate_all

ETHNICITY = {"white": 0, "black": 1, "asian": -2}   # valor usado nas fórmulas da planilha


@dataclass(frozen=True)
class Subject:
    sex: str            # "M" ou "F"
    age: float          # anos; o app exige > 0 (a planilha aceitava 0 e calculava com idade 0)
    ethnicity: int = 0  # 0 branco/outros, 1 negro, -2 asiático


@dataclass
class Results:
    measures: Dict[str, Consolidated] = field(default_factory=dict)
    bmi: Optional[float] = None
    waist_height_ratio: Optional[float] = None
    waist_hip_ratio: Optional[float] = None
    equation: str = equations.DEFAULT_EQUATION
    fat_pct_by_equation: Dict[str, Optional[float]] = field(default_factory=dict)
    fat_pct: Optional[float] = None
    fat_mass: Optional[float] = None
    lean_mass: Optional[float] = None
    fat_pct_reference: Optional[tuple] = None
    trunk_skinfolds: Optional[float] = None
    arm_skinfolds: Optional[float] = None
    leg_skinfolds: Optional[float] = None
    sum6_skinfolds: Optional[float] = None
    z_sum6: Optional[float] = None
    muscle_mass: Optional[float] = None
    muscle_pct: Optional[float] = None
    z_muscle: Optional[float] = None
    bone_mass: Optional[float] = None
    muscle_bone_index: Optional[float] = None
    muscle_bone_reference: Optional[tuple] = None
    lean_arm: Optional[float] = None
    lean_thigh: Optional[float] = None
    lean_calf: Optional[float] = None
    z_lean_arm: Optional[float] = None
    z_lean_thigh: Optional[float] = None
    z_lean_calf: Optional[float] = None
    z_lean_arm_br: Optional[float] = None
    z_lean_thigh_br: Optional[float] = None
    z_lean_calf_br: Optional[float] = None
    endomorphy: Optional[float] = None
    mesomorphy: Optional[float] = None
    ectomorphy: Optional[float] = None
    soma_x: Optional[float] = None
    soma_y: Optional[float] = None
    endomorphy_class: Optional[str] = None
    mesomorphy_class: Optional[str] = None
    ectomorphy_class: Optional[str] = None
    hwr: Optional[float] = None
    cormic_index: Optional[float] = None
    cormic_class: Optional[str] = None
    arm_span_index: Optional[float] = None
    arm_span_class: Optional[str] = None
    robustness_index: Optional[float] = None
    robustness_class: Optional[str] = None
    target_fat_pct: Optional[float] = None
    target_body_mass: Optional[float] = None
    fat_to_lose: Optional[float] = None
    target_fat_mass: Optional[float] = None
    target_muscle_mass: Optional[float] = None
    muscle_to_gain: Optional[float] = None

    def to_dict(self) -> dict:
        d = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "measures"}
        d["measures"] = {k: vars(v) for k, v in self.measures.items()}
        return d


def _sum(f: Dict[str, Optional[float]], *keys) -> Optional[float]:
    vals = [f.get(k) for k in keys]
    return None if any(v is None for v in vals) else sum(vals)


def _poly_endo(x: float) -> float:
    return -0.7182 + 0.1451 * x - 0.00068 * x ** 2 + 0.0000014 * x ** 3


def _z(value: Optional[float], h: float, ref_h: float, mean: float, sd: float, power: int = 1) -> Optional[float]:
    return None if value is None else (value * (ref_h / h) ** power - mean) / sd


def compute(subject: Subject, raw: Mapping[str, Sequence[Optional[float]]], equation: str = equations.DEFAULT_EQUATION,
            target_fat_pct: Optional[float] = 20.0, target_muscle_bone_index: Optional[float] = None) -> Results:
    """Calcula todos os resultados de uma avaliação.

    raw: {"mass": (m1, m2, m3?), "height": (...), ...}, com as chaves de measures.MEASURE_KEYS.
    equation: chave da equação de % de gordura escolhida (ver equations.EQUATIONS).
    target_fat_pct: % de gordura alvo em pontos percentuais (padrão 20).
    """
    sex, age, eth = subject.sex, subject.age, subject.ethnicity
    male = sex == "M"
    sex_coef = 1 if male else 0
    cons = consolidate_all(raw)
    f = {k: c.final for k, c in cons.items()}
    r = Results(measures=cons, equation=equation)
    h, mass = f["height"], f["mass"]

    # índices simples
    if mass and h:
        r.bmi = mass / (h / 100) ** 2
    if f["waist"] and h:
        r.waist_height_ratio = f["waist"] / h
    if f["waist"] and f["hip"]:
        r.waist_hip_ratio = f["waist"] / f["hip"]

    # gordura corporal
    r.fat_pct_by_equation = equations.fat_pct_all(sex, f, age, eth)
    r.fat_pct = r.fat_pct_by_equation.get(equation)
    r.fat_pct_reference = references.fat_pct_reference(sex, age)
    if r.fat_pct is not None and mass:
        r.fat_mass = r.fat_pct * mass
        r.lean_mass = mass - r.fat_mass

    # dobras
    r.trunk_skinfolds = _sum(f, "sf_subscapular", "sf_iliac", "sf_supraspinal", "sf_abdominal")
    r.arm_skinfolds = _sum(f, "sf_triceps", "sf_biceps")
    r.leg_skinfolds = _sum(f, "sf_calf", "sf_thigh")
    r.sum6_skinfolds = _sum(f, "sf_triceps", "sf_subscapular", "sf_supraspinal", "sf_abdominal", "sf_thigh", "sf_calf")
    if r.sum6_skinfolds is not None and h:
        r.z_sum6 = _z(r.sum6_skinfolds, h, 176.1, 72.7, 24.1) if male else _z(r.sum6_skinfolds, h, 162.4, 104.6, 33.7)

    # perímetros corrigidos (magros)
    if f["arm_relaxed"] is not None and f["sf_triceps"] is not None:
        r.lean_arm = f["arm_relaxed"] - 0.31416 * f["sf_triceps"]
    if f["thigh"] is not None and f["sf_thigh"] is not None:
        r.lean_thigh = f["thigh"] - 0.31416 * f["sf_thigh"]
    if f["calf"] is not None and f["sf_calf"] is not None:
        r.lean_calf = f["calf"] - 0.31416 * f["sf_calf"]
    if h:
        # escores-z (referência da planilha) e na amostra brasileira
        r.z_lean_arm = _z(r.lean_arm, h, 176.1, 29.6, 3.6) if male else _z(r.lean_arm, h, 162.4, 21.6, 2.1)
        r.z_lean_thigh = _z(r.lean_thigh, h, 176.1, 49.7, 3.8) if male else _z(r.lean_thigh, h, 162.4, 42.9, 3.6)
        r.z_lean_calf = _z(r.lean_calf, h, 176.1, 34.8, 3.0) if male else _z(r.lean_calf, h, 162.4, 30.4, 2.4)
        r.z_lean_arm_br = _z(r.lean_arm, h, 174.9, 28.8, 3.4) if male else _z(r.lean_arm, h, 161.5, 21.8, 2.3)
        r.z_lean_thigh_br = _z(r.lean_thigh, h, 174.9, 49.2, 3.9) if male else _z(r.lean_thigh, h, 161.5, 43.1, 3.7)
        r.z_lean_calf_br = _z(r.lean_calf, h, 174.9, 34.6, 3.1) if male else _z(r.lean_calf, h, 161.5, 30.4, 2.3)

    # massa muscular (Lee et al., 2000, como na planilha) e óssea
    need = ("height", "arm_relaxed", "thigh", "calf", "sf_triceps", "sf_thigh", "sf_calf")
    if all(f[k] is not None for k in need):
        cag = f["arm_relaxed"] - f["sf_triceps"] * 0.314
        ctg = f["thigh"] - f["sf_thigh"] * 0.314
        ccg = f["calf"] - f["sf_calf"] * 0.314
        r.muscle_mass = (h * 0.01) * (0.00744 * cag ** 2 + 0.00088 * ctg ** 2 + 0.00441 * ccg ** 2) \
            + 2.4 * sex_coef - 0.048 * age + eth + 7.8
        if mass:
            r.muscle_pct = r.muscle_mass / mass
        r.z_muscle = _z(r.muscle_mass, h, 176.1, 33.8, 4.5, 3) if male else _z(r.muscle_mass, h, 162.4, 21.4, 2.3, 3)
    if all(f[k] is not None for k in ("height", "d_wrist", "d_femur")):
        r.bone_mass = 3.02 * ((h / 100) ** 2 * (f["d_wrist"] / 100) * (f["d_femur"] / 100) * 400) ** 0.712
    r.muscle_bone_reference = references.muscle_bone_reference(sex)
    if r.muscle_mass is not None and r.bone_mass and age and age > 0:
        r.muscle_bone_index = r.muscle_mass / r.bone_mass

    # somatotipo (Heath & Carter)
    if all(f[k] is not None for k in ("height", "sf_triceps", "sf_subscapular", "sf_supraspinal")):
        r.endomorphy = _poly_endo((f["sf_triceps"] + f["sf_subscapular"] + f["sf_supraspinal"]) * (170.18 / h))
    if all(f[k] is not None for k in ("height", "d_humerus", "d_femur", "arm_flexed", "calf", "sf_triceps", "sf_calf")):
        r.mesomorphy = (0.858 * f["d_humerus"] + 0.601 * f["d_femur"] + 0.188 * (f["arm_flexed"] - f["sf_triceps"] / 10)
                        + 0.161 * (f["calf"] - f["sf_calf"] / 10) - 0.131 * h + 4.5)
    if mass and h:
        r.hwr = h / mass ** (1 / 3)
        r.ectomorphy = (0.732 * r.hwr - 28.58 if r.hwr > 40.75 else
                        0.463 * r.hwr - 17.63 if r.hwr > 38.25 else 0.1)
    if None not in (r.endomorphy, r.mesomorphy, r.ectomorphy):
        r.soma_x = r.ectomorphy - r.endomorphy
        r.soma_y = 2 * r.mesomorphy - (r.endomorphy + r.ectomorphy)
    r.endomorphy_class = references.somatotype_class(r.endomorphy)
    r.mesomorphy_class = references.somatotype_class(r.mesomorphy)
    r.ectomorphy_class = references.somatotype_class(r.ectomorphy)

    # proporções e robustez
    if f["sitting_height"] and h:
        r.cormic_index = f["sitting_height"] / h * 100
    if f["arm_span"] and h:
        r.arm_span_index = f["arm_span"] / h * 100
    r.cormic_class = references.cormic_class(r.cormic_index, sex)
    r.arm_span_class = references.arm_span_class(r.arm_span_index)
    if f["d_humerus"] and h:
        r.robustness_index = 100 * (f["d_humerus"] * 10 / h)
    r.robustness_class = references.robustness_class(r.robustness_index, sex, age)

    # metas
    if target_fat_pct and r.lean_mass is not None and mass:
        r.target_fat_pct = target_fat_pct
        r.target_body_mass = r.lean_mass * 100 / (100 - target_fat_pct)
        r.fat_to_lose = mass - r.target_body_mass
        r.target_fat_mass = r.fat_mass - r.fat_to_lose
    if target_muscle_bone_index and r.bone_mass and r.muscle_mass is not None:
        r.target_muscle_mass = target_muscle_bone_index * r.bone_mass
        r.muscle_to_gain = r.target_muscle_mass - r.muscle_mass
    return r
