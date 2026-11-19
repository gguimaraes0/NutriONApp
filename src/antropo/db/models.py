"""Modelos de dados (o banco guarda só as medidas brutas; resultados são recalculados)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional


@dataclass
class Patient:
    name: str
    sex: str                      # "M" | "F"
    birth_date: date
    ethnicity: str = "white"      # white | black | asian
    athlete: bool = False
    sport: str = ""
    company: str = ""
    email: str = ""
    phone: str = ""
    language: str = "pt"          # pt | en | es
    notes: str = ""
    archived: bool = False
    id: Optional[int] = None


@dataclass
class Assessment:
    patient_id: int
    date: date
    measures: Dict[str, List[Optional[float]]] = field(default_factory=dict)  # {"mass": [m1, m2, m3]}
    equation: str = "guedes"
    target_fat_pct: float = 20.0
    notes: str = ""
    id: Optional[int] = None
    guidance: str = ""                      # orientações para o paciente (saem no relatório dele)
    next_visit: Optional[date] = None        # data do próximo retorno
