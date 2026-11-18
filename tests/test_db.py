import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from antropo import services
from antropo.db import Assessment, Patient, Repository, ValidationError, connect
from antropo.db.database import SCHEMA_VERSION

GOLDEN = json.loads((Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))
G = {s["id"]: s["measures"] for s in GOLDEN}
BIRTH = date(1990, 1, 1)


def make_patient(**kw):
    base = dict(name="Paciente Teste", sex="M", birth_date=BIRTH)
    base.update(kw)
    return Patient(**base)


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        self.repo = Repository(self.conn)

    def test_schema_version(self):
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)

    def test_patient_roundtrip(self):
        p = self.repo.add_patient(make_patient(name="  Ana  ", sex="F", ethnicity="asian", athlete=True,
                                               language="es", company="X"))
        got = self.repo.get_patient(p.id)
        self.assertEqual((got.name, got.sex, got.ethnicity, got.athlete, got.language, got.company),
                         ("Ana", "F", "asian", True, "es", "X"))
        self.assertEqual(got.birth_date, BIRTH)

    def test_patient_validation(self):
        bad = [dict(name=" "), dict(sex="X"), dict(birth_date=date.today() + timedelta(days=1)),
               dict(birth_date=None), dict(ethnicity="x"), dict(language="fr")]
        for kw in bad:
            with self.subTest(kw), self.assertRaises(ValidationError):
                self.repo.add_patient(make_patient(**kw))

    def test_update_and_archive(self):
        p = self.repo.add_patient(make_patient())
        p.name, p.archived = "Novo Nome", True
        self.repo.update_patient(p)
        self.assertEqual(self.repo.get_patient(p.id).name, "Novo Nome")
        self.assertEqual(self.repo.list_patients(), [])
        self.assertEqual(len(self.repo.list_patients(include_archived=True)), 1)

    def test_search_and_order_by_last_assessment(self):
        a = self.repo.add_patient(make_patient(name="Ana", company="Acme"))
        b = self.repo.add_patient(make_patient(name="Bruno"))
        c = self.repo.add_patient(make_patient(name="Carla"))
        self.repo.add_assessment(Assessment(a.id, date(2024, 1, 10), {"mass": [80, 80]}))
        self.repo.add_assessment(Assessment(b.id, date(2024, 6, 10), {"mass": [80, 80]}))
        self.assertEqual([p.name for p in self.repo.list_patients()], ["Bruno", "Ana", "Carla"])
        self.assertEqual([p.name for p in self.repo.list_patients("acme")], ["Ana"])
        self.assertEqual([p.name for p in self.repo.list_patients("BRU")], ["Bruno"])
        self.assertEqual(c.id and len(self.repo.list_patients("zzz")), 0)

    def test_assessments_in_chronological_order(self):
        p = self.repo.add_patient(make_patient())
        for d in (date(2024, 5, 1), date(2024, 1, 1), date(2024, 3, 1)):
            self.repo.add_assessment(Assessment(p.id, d, {"mass": [80, 80]}))
        self.assertEqual([a.date for a in self.repo.list_assessments(p.id)],
                         [date(2024, 1, 1), date(2024, 3, 1), date(2024, 5, 1)])

    def test_assessment_validation(self):
        p = self.repo.add_patient(make_patient())
        ok = date(2024, 1, 1)
        bad = [Assessment(p.id, BIRTH, {}), Assessment(p.id, date.today() + timedelta(days=1), {}),
               Assessment(p.id, ok, {"peso": [1, 1]}), Assessment(p.id, ok, {"mass": [80, "abc"]}),
               Assessment(p.id, ok, {"mass": [80, -3]}), Assessment(p.id, ok, {"mass": [1, 2, 3, 4]}),
               Assessment(p.id, ok, {"mass": [80, 80]}, equation="anitelli"),   # equação só feminina
               Assessment(p.id, ok, {"mass": [80, 80]}, target_fat_pct=0),
               Assessment(999, ok, {})]
        for a in bad:
            with self.subTest(a), self.assertRaises(ValidationError):
                self.repo.add_assessment(a)

    def test_measures_blank_and_numeric_strings(self):
        p = self.repo.add_patient(make_patient())
        a = self.repo.add_assessment(Assessment(p.id, date(2024, 1, 1), {"mass": ["80,0".replace(",", "."), "", None]}))
        self.assertEqual(self.repo.get_assessment(a.id).measures["mass"], [80.0, None, None])

    def test_delete_patient_cascades(self):
        p = self.repo.add_patient(make_patient())
        a = self.repo.add_assessment(Assessment(p.id, date(2024, 1, 1), {"mass": [80, 80]}))
        self.repo.delete_patient(p.id)
        self.assertIsNone(self.repo.get_assessment(a.id))

    def test_newer_database_is_refused(self):
        conn = sqlite3.connect(":memory:")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        from antropo.db.database import migrate
        with self.assertRaises(RuntimeError):
            migrate(conn)


class ServicesTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect(":memory:")
        self.repo = Repository(self.conn)
        self.p = self.repo.add_patient(make_patient())
        self.ids = []
        for key, d in (("g1_idade35", date(2025, 1, 1)), ("g2_idade0", date(2025, 3, 1)), ("g3_idade35", date(2025, 5, 1))):
            a = self.repo.add_assessment(Assessment(self.p.id, d, {k: v for k, v in G[key].items()}))
            self.ids.append(a.id)

    def test_age_uses_365_25(self):
        self.assertAlmostEqual(services.age_at(date(1990, 1, 1), date(2025, 1, 1)), 35.0007, places=3)

    def test_history_numbers_and_diffs(self):
        h = services.history(self.repo, self.p.id)
        self.assertEqual([e.number for e in h], [1, 2, 3])
        self.assertIsNone(h[0].diff_previous)
        self.assertAlmostEqual(h[2].diff_previous["measure:mass"], 83.3 - 85.5)
        self.assertAlmostEqual(h[1].results.fat_pct_by_equation["guedes"], h[1].results.fat_pct)

    def test_compare_any_two(self):
        d = services.compare(self.repo, self.p.id, self.ids[0], self.ids[2])
        self.assertAlmostEqual(d["measure:mass"], 83.3 - 87.1)
        self.assertLess(d["fat_mass"], 0)

    def test_compare_rejects_foreign_assessment(self):
        other = self.repo.add_patient(make_patient(name="Outro"))
        foreign = self.repo.add_assessment(Assessment(other.id, date(2025, 1, 1), {"mass": [80, 80]}))
        with self.assertRaises(ValueError):
            services.compare(self.repo, self.p.id, self.ids[0], foreign.id)

    def test_history_of_missing_patient(self):
        self.assertEqual(services.history(self.repo, 12345), [])

    def test_backup_is_a_valid_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = services.backup_database(self.conn, Path(tmp) / "b")
            copy = connect(dest)
            self.assertEqual(len(Repository(copy).list_assessments(self.p.id)), 3)
            copy.close()


if __name__ == "__main__":
    unittest.main()


class TrashAndRestoreTest(unittest.TestCase):
    def setUp(self):
        from antropo.db import Repository, connect
        self.conn = connect(":memory:")
        self.repo = Repository(self.conn)
        self.p = self.repo.add_patient(Patient("Ana", "F", date(1990, 1, 1)))
        self.a1 = self.repo.add_assessment(Assessment(self.p.id, date(2025, 1, 1), {"mass": [60, 60]}))
        self.a2 = self.repo.add_assessment(Assessment(self.p.id, date(2025, 2, 1), {"mass": [59, 59]}))

    def test_delete_goes_to_trash_and_restores(self):
        self.repo.delete_assessment(self.a1.id)
        self.assertEqual([a.id for a in self.repo.list_assessments(self.p.id)], [self.a2.id])
        self.assertIsNone(self.repo.get_assessment(self.a1.id))
        self.assertEqual([a.id for a in self.repo.list_deleted_assessments(self.p.id)], [self.a1.id])
        self.repo.restore_assessment(self.a1.id)
        self.assertEqual(len(self.repo.list_assessments(self.p.id)), 2)
        self.assertEqual(self.repo.list_deleted_assessments(self.p.id), [])

    def test_purge_only_deleted(self):
        self.repo.purge_assessment(self.a1.id)                       # não está na lixeira: nada acontece
        self.assertIsNotNone(self.repo.get_assessment(self.a1.id))
        self.repo.delete_assessment(self.a1.id)
        self.repo.purge_assessment(self.a1.id)
        self.assertIsNone(self.repo.get_assessment(self.a1.id, include_deleted=True))

    def test_purge_old_trash(self):
        self.repo.delete_assessment(self.a1.id)
        self.conn.execute("UPDATE assessments SET deleted_at=datetime('now','-90 days') WHERE id=?", (self.a1.id,))
        self.repo.delete_assessment(self.a2.id)
        self.assertEqual(self.repo.purge_trash_older_than(60), 1)
        self.assertIsNone(self.repo.get_assessment(self.a1.id, include_deleted=True))
        self.assertIsNotNone(self.repo.get_assessment(self.a2.id, include_deleted=True))

    def test_migrates_v1_database(self):
        import sqlite3
        from antropo.db.database import MIGRATIONS, migrate
        c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
        c.executescript(MIGRATIONS[1]); c.execute("PRAGMA user_version = 1")
        c.execute("INSERT INTO patients(name,sex,birth_date) VALUES ('X','M','1990-01-01')")
        c.execute("INSERT INTO assessments(patient_id,date,measures) VALUES (1,'2025-01-01','{}')")
        migrate(c)
        self.assertEqual(c.execute("SELECT deleted_at FROM assessments").fetchone()[0], None)

    def test_restore_database(self):
        import tempfile
        from pathlib import Path
        from antropo import services
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            bk = services.backup_database(self.conn, d / "bk")
            self.repo.add_patient(Patient("Depois do backup", "M", date(1980, 1, 1)))
            self.assertEqual(len(self.repo.list_patients()), 2)
            safety = services.restore_database(self.conn, bk, d / "seg")
            self.assertEqual([p.name for p in self.repo.list_patients()], ["Ana"])
            self.assertTrue(safety.exists() and safety.name.startswith(services.SAFETY_PREFIX))
            self.repo.add_patient(Patient("Novo", "M", date(1980, 1, 1)))          # conexão continua utilizável
            self.assertEqual(len(self.repo.list_patients()), 2)

    def test_validate_backup_rejects_bad_files(self):
        import sqlite3, tempfile
        from pathlib import Path
        from antropo import services
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with self.assertRaises(ValueError):
                services.validate_backup(d / "nao-existe.db")
            txt = d / "lixo.db"; txt.write_text("isso não é um banco")
            with self.assertRaises(ValueError):
                services.validate_backup(txt)
            other = d / "outro.db"; c = sqlite3.connect(other); c.execute("create table x(a)"); c.commit(); c.close()
            with self.assertRaises(ValueError):
                services.validate_backup(other)
            newer = d / "novo.db"; c = sqlite3.connect(newer)
            c.executescript("create table patients(id); create table assessments(id); pragma user_version = 99;")
            c.close()
            with self.assertRaises(ValueError):
                services.validate_backup(newer)
