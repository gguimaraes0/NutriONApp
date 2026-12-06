import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from antropo.importer import ROWS, read_workbook, read_workbooks


def make_sheet(wb, name, mass, date_av, birth=datetime(1990, 1, 1)):
    ws = wb.create_sheet(name)
    ws["B2"], ws["F2"], ws["H2"], ws["J2"] = " Maria S. ", 0, -2, "Sim"
    ws["C3"], ws["G3"] = birth, date_av
    ws["B5"], ws["B6"], ws["F4"], ws["G6"] = "Judô", "Clube X", "m@x.com", "1199"
    if mass:
        ws["C10"], ws["D10"], ws["H10"] = mass, mass + 0.2, None
        ws["C11"], ws["D11"] = "170,5", 170.5            # texto com vírgula
        ws["C22"] = 0                                       # zero é ignorado
    return ws


class ImporterTest(unittest.TestCase):
    def build(self):
        wb = Workbook(); wb.active.title = "Instruções"
        make_sheet(wb, "Av.2", 70, datetime(2025, 3, 1))
        make_sheet(wb, "Av.1", 72, datetime(2025, 1, 1))
        make_sheet(wb, "Av.3", None, None)                  # vazia
        make_sheet(wb, "Av.4", 69, None)                    # sem data
        wb.create_sheet("Longitudinal")
        d = tempfile.mkdtemp(); p = Path(d) / "x.xlsx"; wb.save(p)
        return p

    def test_read(self):
        r = read_workbook(self.build())
        pt = r.patient
        self.assertEqual((pt.name, pt.sex, pt.ethnicity, pt.athlete, pt.sport, pt.company, pt.email, pt.phone),
                         ("Maria S.", "F", "asian", True, "Judô", "Clube X", "m@x.com", "1199"))
        self.assertEqual([a.tab for a in r.assessments], ["Av.1", "Av.2", "Av.4"])   # por data; sem data por último
        self.assertEqual(r.empty_tabs, ["Av.3"])
        a1 = r.assessments[0]
        self.assertEqual(a1.measures["mass"], [72.0, 72.2, None])
        self.assertEqual(a1.measures["height"], [170.5, 170.5, None])
        self.assertNotIn("sf_triceps", a1.measures)
        self.assertIsNone(r.assessments[2].date)
        self.assertFalse(r.birth_missing)

    def test_tabs_with_shifted_rows(self):
        wb = Workbook(); wb.active.title = "Av.1"
        wb.active["B2"] = "Fulano"; wb.active["A10"] = "Massa corporal, kg"; wb.active["C10"] = 80
        ws = wb.create_sheet("Av.2")                       # medidas 2 linhas acima, como na planilha real
        ws["A8"], ws["C8"], ws["D8"] = "Massa corporal, kg", 78, 78
        ws["A15"], ws["C15"] = "Cintura", 88                # cintura: linha 17 na Av.1, 15 aqui
        ws["G3"] = datetime(2025, 5, 5)
        d = tempfile.mkdtemp(); p = Path(d) / "s.xlsx"; wb.save(p)
        r = read_workbook(p)
        a2 = [a for a in r.assessments if a.tab == "Av.2"][0]
        self.assertEqual(a2.measures["mass"], [78.0, 78.0, None])
        self.assertEqual(a2.measures["waist"], [88.0, None, None])

    def test_no_assessment_tabs(self):
        wb = Workbook(); d = tempfile.mkdtemp(); p = Path(d) / "y.xlsx"; wb.save(p)
        with self.assertRaises(ValueError):
            read_workbook(p)

    def test_birth_missing_flag(self):
        wb = Workbook(); wb.active.title = "Av.1"
        wb.active["B2"] = "Fulano"; wb.active["C10"] = 80
        d = tempfile.mkdtemp(); p = Path(d) / "z.xlsx"; wb.save(p)
        r = read_workbook(p)
        self.assertTrue(r.birth_missing)
        self.assertEqual(r.patient.sex, "F")                 # sexo vazio não vira masculino por engano


class MultiFileTest(unittest.TestCase):
    """Um paciente com mais de uma planilha (6 avaliações por arquivo) vira um só, sem repetir avaliações."""

    def save(self, folder, name, sheets):
        wb = Workbook(); wb.active.title = "Instruções"
        for tab, mass, d in sheets:
            make_sheet(wb, tab, mass, d)
        p = Path(folder) / name; wb.save(p); return p

    def test_same_patient_across_files_is_merged(self):
        d = tempfile.mkdtemp()
        f1 = self.save(d, "AVALIAÇÃO MARIA.xlsx", [("Av.1", 72, datetime(2025, 1, 1)), ("Av.2", 71, datetime(2025, 2, 1))])
        f2 = self.save(d, "AVALIAÇÃO MARIA 2.xlsx", [("Av.1", 70, datetime(2025, 3, 1)), ("Av.2", 69, datetime(2025, 4, 1)),
                                                      ("Av.3", 71, datetime(2025, 2, 1))])      # repete a Av.2 do 1º arquivo
        groups, errors = read_workbooks([f2, f1])
        self.assertEqual(errors, [])
        self.assertEqual(len(groups), 1)
        dates = [a.date.month for a in groups[0].assessments]
        self.assertEqual(dates, [1, 2, 3, 4])                      # em ordem de data, sem a Av.2 repetida
        self.assertTrue(all(a.source for a in groups[0].assessments))

    def test_different_patients_stay_separate_and_bad_file_is_reported(self):
        d = tempfile.mkdtemp()
        f1 = self.save(d, "a.xlsx", [("Av.1", 72, datetime(2025, 1, 1))])
        wb = Workbook(); wb.active.title = "Av.1"; wb.active["B2"] = "João Pedro"; wb.active["C10"] = 80
        f2 = Path(d) / "b.xlsx"; wb.save(f2)
        bad = Path(d) / "c.xlsx"; bad.write_bytes(b"nao e excel")
        groups, errors = read_workbooks([f1, f2, bad])
        self.assertEqual(sorted(g.patient.name for g in groups), ["João Pedro", "Maria S."])
        self.assertEqual(len(errors), 1)
        self.assertIn("c.xlsx", errors[0])


if __name__ == "__main__":
    unittest.main()
