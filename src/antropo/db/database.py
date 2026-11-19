"""Conexão SQLite e migrações de esquema (controladas por PRAGMA user_version)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 3

MIGRATIONS = {
    1: """
    CREATE TABLE patients (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        sex         TEXT NOT NULL CHECK (sex IN ('M','F')),
        birth_date  TEXT NOT NULL,                       -- AAAA-MM-DD
        ethnicity   TEXT NOT NULL DEFAULT 'white' CHECK (ethnicity IN ('white','black','asian')),
        athlete     INTEGER NOT NULL DEFAULT 0,
        sport       TEXT NOT NULL DEFAULT '',
        company     TEXT NOT NULL DEFAULT '',
        email       TEXT NOT NULL DEFAULT '',
        phone       TEXT NOT NULL DEFAULT '',
        language    TEXT NOT NULL DEFAULT 'pt' CHECK (language IN ('pt','en','es')),
        notes       TEXT NOT NULL DEFAULT '',
        archived    INTEGER NOT NULL DEFAULT 0,
        created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE assessments (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id  INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        date        TEXT NOT NULL,                       -- AAAA-MM-DD
        equation    TEXT NOT NULL DEFAULT 'guedes',
        target_fat_pct REAL NOT NULL DEFAULT 20,
        measures    TEXT NOT NULL,                       -- JSON {"mass":[m1,m2,m3], ...}
        notes       TEXT NOT NULL DEFAULT '',
        created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX idx_assessments_patient ON assessments(patient_id, date);
    CREATE INDEX idx_patients_name ON patients(name);
    """,
    2: """
    ALTER TABLE assessments ADD COLUMN deleted_at TEXT;      -- lixeira: preenchido = avaliação excluída
    """,
    3: """
    ALTER TABLE assessments ADD COLUMN guidance TEXT NOT NULL DEFAULT '';   -- orientações que saem no relatório do paciente
    ALTER TABLE assessments ADD COLUMN next_visit TEXT;                     -- data do próximo retorno (AAAA-MM-DD)
    """,
}


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    """Abre (e cria/atualiza, se preciso) o banco de dados."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"O banco é de uma versão mais nova do programa (esquema {current}); atualize o programa.")
    for version in range(current + 1, SCHEMA_VERSION + 1):
        conn.executescript(MIGRATIONS[version])
        conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
