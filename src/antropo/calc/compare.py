"""Comparação Anterior × Atual entre duas avaliações (quaisquer duas do histórico)."""
from __future__ import annotations

from typing import Dict, Optional

from .engine import Results

COMPARABLE = (
    "bmi", "waist_height_ratio", "waist_hip_ratio", "fat_pct", "fat_mass", "lean_mass",
    "trunk_skinfolds", "arm_skinfolds", "leg_skinfolds", "sum6_skinfolds", "z_sum6",
    "muscle_mass", "muscle_pct", "z_muscle", "bone_mass", "muscle_bone_index",
    "lean_arm", "lean_thigh", "lean_calf", "z_lean_arm", "z_lean_thigh", "z_lean_calf",
    "endomorphy", "mesomorphy", "ectomorphy", "soma_x", "soma_y",
)


def diff(previous: Results, current: Results) -> Dict[str, Optional[float]]:
    """Atual - Anterior para cada indicador (None se um dos lados não existe).
    Inclui também a diferença das medidas finais (ex.: "measure:mass")."""
    out: Dict[str, Optional[float]] = {}
    for name in COMPARABLE:
        a, b = getattr(previous, name), getattr(current, name)
        out[name] = None if a is None or b is None else b - a
    for key, c in current.measures.items():
        a = previous.measures.get(key)
        out[f"measure:{key}"] = None if a is None or a.final is None or c.final is None else c.final - a.final
    return out
