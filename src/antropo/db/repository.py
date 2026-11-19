"""Acesso aos dados de pacientes e avaliações, com validação."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import List, Optional

from ..calc import EQUATIONS, MEASURE_KEYS
from .models import Assessment, Patient

ETHNICITIES = ("white", "black", "asian")
LANGUAGES = ("pt", "en", "es")


class ValidationError(ValueError):
    """Dado inválido; a mensagem é própria para mostrar ao usuário."""


def _clean_measures(measures) -> dict:
    out = {}
    for key, vals in (measures or {}).items():
        if key not in MEASURE_KEYS:
            raise ValidationError(f"Medida desconhecida: {key}")
        vals = list(vals or [])
        if len(vals) > 3:
            raise ValidationError(f"Medida {key}: no máximo 3 coletas")
        cleaned = []
        for v in vals:
            if v in (None, ""):
                cleaned.append(None)
                continue
            try:
                n = float(v)
            except (TypeError, ValueError):
                raise ValidationError(f"Medida {key}: valor inválido ({v!r})") from None
            if not 0 < n < 1000 or n != n:
                raise ValidationError(f"Medida {key}: valor fora do intervalo ({v})")
            cleaned.append(n)
        out[key] = cleaned
    return out


class Repository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ---- pacientes -------------------------------------------------------
    @staticmethod
    def _validate_patient(p: Patient) -> None:
        if not p.name or not p.name.strip():
            raise ValidationError("Informe o nome do paciente")
        if p.sex not in ("M", "F"):
            raise ValidationError("Sexo deve ser M ou F")
        if not isinstance(p.birth_date, date):
            raise ValidationError("Informe a data de nascimento")
        if p.birth_date >= date.today():
            raise ValidationError("A data de nascimento deve ser anterior a hoje")
        if p.ethnicity not in ETHNICITIES:
            raise ValidationError("Etnia inválida")
        if p.language not in LANGUAGES:
            raise ValidationError("Idioma inválido")

    @staticmethod
    def _patient(row) -> Patient:
        return Patient(id=row["id"], name=row["name"], sex=row["sex"], birth_date=date.fromisoformat(row["birth_date"]),
                       ethnicity=row["ethnicity"], athlete=bool(row["athlete"]), sport=row["sport"],
                       company=row["company"], email=row["email"], phone=row["phone"], language=row["language"],
                       notes=row["notes"], archived=bool(row["archived"]))

    def add_patient(self, p: Patient) -> Patient:
        self._validate_patient(p)
        cur = self.conn.execute(
            "INSERT INTO patients(name,sex,birth_date,ethnicity,athlete,sport,company,email,phone,language,notes,archived)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (p.name.strip(), p.sex, p.birth_date.isoformat(), p.ethnicity, int(p.athlete), p.sport, p.company,
             p.email, p.phone, p.language, p.notes, int(p.archived)))
        self.conn.commit()
        p.id = cur.lastrowid
        p.name = p.name.strip()
        return p

    def update_patient(self, p: Patient) -> None:
        if p.id is None:
            raise ValidationError("Paciente sem id")
        self._validate_patient(p)
        self.conn.execute(
            "UPDATE patients SET name=?,sex=?,birth_date=?,ethnicity=?,athlete=?,sport=?,company=?,email=?,phone=?,"
            "language=?,notes=?,archived=? WHERE id=?",
            (p.name.strip(), p.sex, p.birth_date.isoformat(), p.ethnicity, int(p.athlete), p.sport, p.company,
             p.email, p.phone, p.language, p.notes, int(p.archived), p.id))
        self.conn.commit()

    def get_patient(self, patient_id: int) -> Optional[Patient]:
        row = self.conn.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()
        return self._patient(row) if row else None

    def list_patients(self, search: str = "", include_archived: bool = False) -> List[Patient]:
        """Ordena pela avaliação mais recente (pacientes sem avaliação, por último, em ordem alfabética)."""
        like = f"%{search.strip().lower()}%"
        rows = self.conn.execute(
            "SELECT p.*, (SELECT MAX(date) FROM assessments a WHERE a.patient_id=p.id) AS last_date FROM patients p "
            "WHERE (? = 1 OR p.archived = 0) AND (lower(p.name) LIKE ? OR lower(p.company) LIKE ?) "
            "ORDER BY last_date IS NULL, last_date DESC, lower(p.name)",
            (int(include_archived), like, like)).fetchall()
        return [self._patient(r) for r in rows]

    def delete_patient(self, patient_id: int) -> None:
        """Exclui o paciente e todas as suas avaliações (irreversível; prefira arquivar)."""
        self.conn.execute("DELETE FROM patients WHERE id=?", (patient_id,))
        self.conn.commit()

    # ---- avaliações ------------------------------------------------------
    def _validate_assessment(self, a: Assessment, patient: Patient) -> dict:
        if not isinstance(a.date, date):
            raise ValidationError("Informe a data da avaliação")
        if a.date <= patient.birth_date:
            raise ValidationError("A data da avaliação deve ser posterior ao nascimento")
        if a.date > date.today():
            raise ValidationError("A data da avaliação não pode estar no futuro")
        if a.equation not in EQUATIONS[patient.sex]:
            raise ValidationError(f"Equação {a.equation!r} não existe para este sexo")
        if not 0 < a.target_fat_pct < 100:
            raise ValidationError("% de gordura alvo deve estar entre 0 e 100")
        return _clean_measures(a.measures)

    @staticmethod
    def _assessment(row) -> Assessment:
        return Assessment(id=row["id"], patient_id=row["patient_id"], date=date.fromisoformat(row["date"]),
                          measures=json.loads(row["measures"]), equation=row["equation"],
                          target_fat_pct=row["target_fat_pct"], notes=row["notes"], guidance=row["guidance"],
                          next_visit=date.fromisoformat(row["next_visit"]) if row["next_visit"] else None)

    def add_assessment(self, a: Assessment) -> Assessment:
        patient = self.get_patient(a.patient_id)
        if patient is None:
            raise ValidationError("Paciente não encontrado")
        a.measures = self._validate_assessment(a, patient)
        cur = self.conn.execute(
            "INSERT INTO assessments(patient_id,date,equation,target_fat_pct,measures,notes,guidance,next_visit) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (a.patient_id, a.date.isoformat(), a.equation, a.target_fat_pct, json.dumps(a.measures), a.notes,
             a.guidance, a.next_visit.isoformat() if a.next_visit else None))
        self.conn.commit()
        a.id = cur.lastrowid
        return a

    def update_assessment(self, a: Assessment) -> None:
        patient = self.get_patient(a.patient_id)
        if a.id is None or patient is None:
            raise ValidationError("Avaliação ou paciente não encontrado")
        a.measures = self._validate_assessment(a, patient)
        self.conn.execute("UPDATE assessments SET date=?,equation=?,target_fat_pct=?,measures=?,notes=?,guidance=?,next_visit=? WHERE id=?",
                          (a.date.isoformat(), a.equation, a.target_fat_pct, json.dumps(a.measures), a.notes,
                           a.guidance, a.next_visit.isoformat() if a.next_visit else None, a.id))
        self.conn.commit()

    def get_assessment(self, assessment_id: int, include_deleted: bool = False) -> Optional[Assessment]:
        sql = "SELECT * FROM assessments WHERE id=?" + ("" if include_deleted else " AND deleted_at IS NULL")
        row = self.conn.execute(sql, (assessment_id,)).fetchone()
        return self._assessment(row) if row else None

    def list_assessments(self, patient_id: int) -> List[Assessment]:
        """Em ordem cronológica (a 1ª da lista é a Av.1)."""
        rows = self.conn.execute("SELECT * FROM assessments WHERE patient_id=? AND deleted_at IS NULL ORDER BY date, id",
                                 (patient_id,)).fetchall()
        return [self._assessment(r) for r in rows]

    def delete_assessment(self, assessment_id: int) -> None:
        """Vai para a lixeira (pode ser recuperada); `purge_assessment` apaga de vez."""
        self.conn.execute("UPDATE assessments SET deleted_at=datetime('now') WHERE id=? AND deleted_at IS NULL",
                          (assessment_id,))
        self.conn.commit()

    def list_deleted_assessments(self, patient_id: int) -> List[Assessment]:
        rows = self.conn.execute("SELECT * FROM assessments WHERE patient_id=? AND deleted_at IS NOT NULL "
                                 "ORDER BY deleted_at DESC, id DESC", (patient_id,)).fetchall()
        return [self._assessment(r) for r in rows]

    def restore_assessment(self, assessment_id: int) -> None:
        self.conn.execute("UPDATE assessments SET deleted_at=NULL WHERE id=?", (assessment_id,))
        self.conn.commit()

    def purge_assessment(self, assessment_id: int) -> None:
        """Apaga de vez uma avaliação que já está na lixeira."""
        self.conn.execute("DELETE FROM assessments WHERE id=? AND deleted_at IS NOT NULL", (assessment_id,))
        self.conn.commit()

    def purge_trash_older_than(self, days: int = 60) -> int:
        cur = self.conn.execute("DELETE FROM assessments WHERE deleted_at IS NOT NULL "
                                "AND deleted_at < datetime('now', ?)", (f"-{int(days)} days",))
        self.conn.commit()
        return cur.rowcount
