import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from antropo.db import Assessment, Patient, Repository, connect
from antropo.exporter import export_csv, export_xlsx

G = {s["id"]: s["measures"] for s in json.loads(
    (Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))}


class ExportDataTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name)
        self.repo = Repository(connect(":memory:"))
        self.p = self.repo.add_patient(Patient("Gustavo G.", "M", date(1990, 1, 1)))
        self.q = self.repo.add_patient(Patient("Maria", "F", date(1995, 1, 1)))
        self.repo.add_assessment(Assessment(self.p.id, date(2025, 1, 10), G["g1_idade35"]))
        self.repo.add_assessment(Assessment(self.p.id, date(2025, 5, 10), G["g3_idade35"]))
        self.repo.add_assessment(Assessment(self.q.id, date(2025, 1, 1), G["fem_idade30"]))

    def tearDown(self):
        self.tmp.cleanup()

    def test_xlsx_all_patients(self):
        wb = load_workbook(export_xlsx(self.repo, self.dir / "t.xlsx"))
        self.assertEqual(wb.sheetnames, ["Pacientes", "Avaliações", "Medidas brutas"])
        self.assertEqual(wb["Pacientes"].max_row, 3)
        av = wb["Avaliações"]
        self.assertEqual(av.max_row, 4)
        head = [c.value for c in av[1]]
        row = {h: c.value for h, c in zip(head, av[3])}              # Gustavo, Av.2
        self.assertEqual((row["Paciente"], row["Av."]), ("Gustavo G.", 2))
        self.assertAlmostEqual(row["Massa corporal"], 83.3, places=1)
        self.assertAlmostEqual(row["% de gordura"], 21.9, delta=0.1)        # em pontos percentuais
        self.assertGreater(wb["Medidas brutas"].max_row, 10)

    def test_single_patient_and_csv(self):
        x = load_workbook(export_xlsx(self.repo, self.dir / "u.xlsx", self.q.id))
        self.assertEqual(x["Avaliações"].max_row, 2)
        path = export_csv(self.repo, self.dir / "t.csv", self.p.id)
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][2], "10/01/2025")
        self.assertIn("87,1", rows[1])                                       # vírgula decimal

    def test_unknown_patient(self):
        with self.assertRaises(ValueError):
            export_xlsx(self.repo, self.dir / "x.xlsx", 999)

    def test_empty_database(self):
        empty = Repository(connect(":memory:"))
        wb = load_workbook(export_xlsx(empty, self.dir / "e.xlsx"))
        self.assertEqual(wb["Avaliações"].max_row, 1)


if __name__ == "__main__":
    unittest.main()
