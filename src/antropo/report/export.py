"""Gera o PDF de uma avaliação do banco e grava na pasta de relatórios configurada."""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from .. import services
from ..db import Repository
from ..settings import Settings
from .longitudinal import build_longitudinal, default_longitudinal_filename
from .patient import build_patient_report, patient_filename
from .pdf import build_report, default_filename


def _free_path(folder: Path, name: str) -> Path:
    """Nunca sobrescreve um relatório existente: acrescenta (2), (3)..."""
    path = folder / name
    n = 2
    while path.exists():
        path = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return path


def export_report(repo: Repository, settings: Settings, assessment_id: int,
                  base_assessment_id: Optional[int] = None, folder: Optional[Path] = None) -> Path:
    """Relatório da avaliação `assessment_id` comparada com `base_assessment_id`.
    Sem base, usa a avaliação imediatamente anterior (ou nenhuma, se for a primeira)."""
    assessment = repo.get_assessment(assessment_id)
    if assessment is None:
        raise ValueError("Avaliação não encontrada")
    patient = repo.get_patient(assessment.patient_id)
    entries = services.history(repo, assessment.patient_id)
    by_id = {e.assessment.id: i for i, e in enumerate(entries)}
    current = entries[by_id[assessment_id]]
    if base_assessment_id is not None:
        if base_assessment_id not in by_id or base_assessment_id == assessment_id:
            raise ValueError("A avaliação-base deve ser outra avaliação do mesmo paciente")
        previous = entries[by_id[base_assessment_id]]
    else:
        i = by_id[assessment_id]
        previous = entries[i - 1] if i > 0 else None
    folder = Path(folder) if folder else settings.resolved_reports_dir()
    folder.mkdir(parents=True, exist_ok=True)
    initial = entries[0] if entries[0] is not current else None
    return build_report(_free_path(folder, default_filename(patient, current)), patient, current, previous, settings,
                        initial)


def export_patient_report(repo: Repository, settings: Settings, assessment_id: int,
                          base_assessment_id: Optional[int] = None, folder: Optional[Path] = None) -> Path:
    """Relatório simples e visual para entregar ao paciente (mesma lógica de comparação do relatório técnico)."""
    assessment = repo.get_assessment(assessment_id)
    if assessment is None:
        raise ValueError("Avaliação não encontrada")
    patient = repo.get_patient(assessment.patient_id)
    entries = services.history(repo, assessment.patient_id)
    by_id = {e.assessment.id: i for i, e in enumerate(entries)}
    i = by_id[assessment_id]
    current = entries[i]
    if base_assessment_id is not None:
        if base_assessment_id not in by_id or base_assessment_id == assessment_id:
            raise ValueError("A avaliação-base deve ser outra avaliação do mesmo paciente")
        previous = entries[by_id[base_assessment_id]]
    else:
        previous = entries[i - 1] if i > 0 else None
    folder = Path(folder) if folder else settings.resolved_reports_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return build_patient_report(_free_path(folder, patient_filename(patient, current)), patient, current, previous,
                                settings, entries)


def export_longitudinal(repo: Repository, settings: Settings, patient_id: int,
                        assessment_ids: Optional[Sequence[int]] = None, folder: Optional[Path] = None) -> Path:
    """Relatório longitudinal do paciente. Sem `assessment_ids`, usa todas as avaliações; com a lista,
    só as escolhidas (continuam em ordem cronológica)."""
    patient = repo.get_patient(patient_id)
    if patient is None:
        raise ValueError("Paciente não encontrado")
    entries = services.history(repo, patient_id)
    if assessment_ids is not None:
        wanted = set(assessment_ids)
        if not wanted <= {e.assessment.id for e in entries}:
            raise ValueError("Há avaliações que não pertencem a este paciente")
        entries = [e for e in entries if e.assessment.id in wanted]
    if not entries:
        raise ValueError("O paciente ainda não tem avaliações")
    folder = Path(folder) if folder else settings.resolved_reports_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return build_longitudinal(_free_path(folder, default_longitudinal_filename(patient, entries)), patient, entries, settings)
