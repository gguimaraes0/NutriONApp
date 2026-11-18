"""Junta banco de dados e motor de cálculo: idade na data da avaliação, resultados e histórico."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from .calc import ETHNICITY, Results, Subject, compute, diff
from .db import Assessment, Patient, Repository


def age_at(birth: date, on: date) -> float:
    """Idade em anos, igual à planilha: dias / 365,25."""
    return (on - birth).days / 365.25


def evaluate(patient: Patient, assessment: Assessment) -> Results:
    subject = Subject(patient.sex, age_at(patient.birth_date, assessment.date), ETHNICITY[patient.ethnicity])
    raw = {k: tuple(v) for k, v in assessment.measures.items()}
    return compute(subject, raw, assessment.equation, assessment.target_fat_pct)


@dataclass
class HistoryEntry:
    number: int                         # 1 = Av.1
    assessment: Assessment
    results: Results
    diff_previous: Optional[Dict[str, Optional[float]]]   # atual - anterior (None na Av.1)


def history(repo: Repository, patient_id: int) -> List[HistoryEntry]:
    patient = repo.get_patient(patient_id)
    if patient is None:
        return []
    entries: List[HistoryEntry] = []
    for i, a in enumerate(repo.list_assessments(patient_id), start=1):
        res = evaluate(patient, a)
        entries.append(HistoryEntry(i, a, res, diff(entries[-1].results, res) if entries else None))
    return entries


def compare(repo: Repository, patient_id: int, base_id: int, current_id: int) -> Dict[str, Optional[float]]:
    """Diferença entre quaisquer duas avaliações do paciente (atual - base)."""
    patient = repo.get_patient(patient_id)
    base, cur = repo.get_assessment(base_id), repo.get_assessment(current_id)
    if patient is None or base is None or cur is None or {base.patient_id, cur.patient_id} != {patient_id}:
        raise ValueError("Avaliações não pertencem ao paciente informado")
    return diff(evaluate(patient, base), evaluate(patient, cur))


BACKUP_PREFIX = "nutrihr-backup-"
_BACKUP_PATTERNS = ("nutrihr-backup-*.db", "antropo-backup-*.db")


def backup_database(conn: sqlite3.Connection, folder: Path) -> Path:
    """Cópia consistente do banco (mesmo com o programa aberto), com data e hora no nome."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{BACKUP_PREFIX}{datetime.now():%Y%m%d-%H%M%S}.db"
    target = sqlite3.connect(str(dest))
    try:
        conn.backup(target)
    finally:
        target.close()
    return dest


def rotate_backups(folder: Path, keep: int) -> List[Path]:
    """Apaga as cópias mais antigas, mantendo as `keep` mais recentes. Devolve as apagadas."""
    folder = Path(folder)
    files = sorted({p for pat in _BACKUP_PATTERNS for p in folder.glob(pat)}, key=lambda p: p.name, reverse=True)
    removed = []
    for old in files[max(keep, 1):]:
        try:
            old.unlink()
            removed.append(old)
        except OSError:
            pass                                      # arquivo em uso: fica para a próxima
    return removed


def auto_backup(conn: sqlite3.Connection, folder: Path, keep: int) -> Optional[Path]:
    """Backup ao fechar o programa. Só copia se houve alteração nesta sessão. Nunca levanta erro."""
    try:
        if conn.total_changes == 0:
            return None
        dest = backup_database(conn, folder)
        rotate_backups(folder, keep)
        return dest
    except Exception:
        return None
