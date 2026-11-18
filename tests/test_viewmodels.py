import unittest
from datetime import date, timedelta

from antropo.db import Assessment, Patient
from antropo.viewmodels import AssessmentForm, parse_number


def patient():
    return Patient("Teste", "M", date(1990, 1, 1), id=1)


class ParseTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_number("72,5"), 72.5)
        self.assertEqual(parse_number(" 72.5 "), 72.5)
        self.assertIsNone(parse_number(""))
        for bad in ("abc", "0", "-3", "1000", "nan", "1,2,3"):
            with self.assertRaises(ValueError):
                parse_number(bad)


class FormTest(unittest.TestCase):
    def test_error_and_third_measure_prompt(self):
        f = AssessmentForm(patient())
        f.set("sf_triceps", 0, "10"); f.set("sf_triceps", 1, "11")      # 9,5% > 5%
        s = f.status("sf_triceps")
        self.assertTrue(s.needs_third)
        self.assertIn("3ª medida", s.message)
        self.assertEqual(f.pending_third(), ["Dobras cutâneas: Tríceps"])
        f.set("sf_triceps", 2, "10,5")
        self.assertFalse(f.status("sf_triceps").needs_third)
        self.assertEqual(f.status("sf_triceps").consolidated.final, 10.5)   # mediana

    def test_within_limit_no_prompt(self):
        f = AssessmentForm(patient())
        f.set("mass", 0, "80"); f.set("mass", 1, "80,5")                   # 0,6% < 1%
        self.assertFalse(f.status("mass").needs_third)
        self.assertAlmostEqual(f.status("mass").consolidated.final, 80.25)

    def test_invalid_blocks_saving(self):
        f = AssessmentForm(patient())
        f.set("mass", 0, "oitenta")
        self.assertIn("Massa corporal: valor inválido", f.errors())
        with self.assertRaises(ValueError):
            f.to_assessment()

    def test_date_rules(self):
        f = AssessmentForm(patient())
        f.date = date.today() + timedelta(days=1)
        self.assertTrue(f.errors())
        f.date = None
        self.assertTrue(f.errors())
        f.date = date(1989, 1, 1)
        self.assertTrue(f.errors())

    def test_preview_needs_basics_then_computes(self):
        f = AssessmentForm(patient())
        self.assertIsNone(f.preview())
        f.set("mass", 0, "80"); f.set("mass", 1, "80")
        self.assertIsNone(f.preview())
        f.set("height", 0, "180"); f.set("height", 1, "180")
        r = f.preview()
        self.assertAlmostEqual(r.bmi, 80 / 1.8 ** 2, places=3)

    def test_roundtrip_with_existing_assessment(self):
        a = Assessment(1, date(2025, 1, 10), {"mass": [80.5, 80.5, None], "height": [180, 180, None]}, "guedes", 18.0,
                       "obs", id=7)
        f = AssessmentForm(patient(), a)
        self.assertEqual(f.text("mass", 0), "80,5")
        self.assertEqual(f.text("mass", 2), "")
        out = f.to_assessment(7)
        self.assertEqual(out.measures["mass"], [80.5, 80.5, None])
        self.assertEqual((out.id, out.target_fat_pct, out.notes), (7, 18.0, "obs"))

    def test_only_filled_measures_are_saved(self):
        f = AssessmentForm(patient())
        f.set("mass", 0, "70")
        self.assertEqual(list(f.measures()), ["mass"])


if __name__ == "__main__":
    unittest.main()


class TablesTest(unittest.TestCase):
    def setUp(self):
        import json
        from pathlib import Path
        from antropo.db import Repository, connect
        from antropo import services
        g = {s["id"]: s["measures"] for s in json.loads(
            (Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))}
        self.repo = Repository(connect(":memory:"))
        self.p = self.repo.add_patient(Patient("Gustavo G.", "M", date(1990, 1, 1)))
        for k, d in (("g1_idade35", date(2025, 1, 10)), ("g3_idade35", date(2025, 5, 10))):
            self.repo.add_assessment(Assessment(self.p.id, d, g[k]))
        self.entries = services.history(self.repo, self.p.id)

    def test_comparison_values(self):
        from antropo.viewmodels import comparison_table
        rows = {r[0]: r for r in comparison_table(self.entries[1].results, self.entries[0].results)}
        self.assertEqual(rows["Massa corporal (kg)"][1:], ("87,1", "83,3", "-3,8"))
        self.assertEqual(rows["% de gordura"][2], "21,9")

    def test_comparison_without_previous(self):
        from antropo.viewmodels import comparison_table
        rows = comparison_table(self.entries[0].results, None)
        self.assertTrue(all(r[1] == "-" and r[3] == "-" for r in rows))
        self.assertEqual(rows[0][2], "87,1")

    def test_longitudinal_table(self):
        from antropo.viewmodels import longitudinal_table
        headers, rows = longitudinal_table(self.entries)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(headers), len(rows[0]))
        self.assertEqual(rows[1][:3], ["Av.2", "10/05/2025", "83,3"])

    def test_subtitle(self):
        from antropo.viewmodels import patient_subtitle
        self.p.athlete, self.p.sport = True, "Judô"
        self.assertIn("Atleta (Judô)", patient_subtitle(self.p, date(2025, 1, 10)))
        self.assertIn("35 anos", patient_subtitle(self.p, date(2025, 1, 10)))


class PlausibleTest(unittest.TestCase):
    def test_unusual_value_warns_but_does_not_block(self):
        f = AssessmentForm(patient())
        f.set("height", 0, "18")
        s = f.status("height")
        self.assertEqual(s.unusual, [0])
        self.assertIn("incomum", s.message)
        self.assertEqual(f.unusual_values(), ["Estatura"])
        self.assertEqual(f.errors(), [])            # só avisa
        f.set("height", 0, "170")
        self.assertEqual(f.unusual_values(), [])

    def test_chart_series(self):
        from antropo.viewmodels import chart_series
        import json
        from pathlib import Path
        from antropo.db import Repository, connect
        from antropo import services
        g = {s["id"]: s["measures"] for s in json.loads(
            (Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))}
        repo = Repository(connect(":memory:"))
        p = repo.add_patient(Patient("X", "M", date(1990, 1, 1)))
        repo.add_assessment(Assessment(p.id, date(2025, 1, 10), g["g1_idade35"]))
        series = chart_series(services.history(repo, p.id))
        title, labels, vals, nd = series[1]
        self.assertEqual((title, labels), ("% de gordura", ["Av.1"]))
        self.assertAlmostEqual(vals[0], 21.9, delta=3)       # em pontos percentuais, não fração


class PrefillTest(unittest.TestCase):
    def test_new_assessment_copies_stable_measures_only(self):
        prev = Assessment(1, date(2025, 1, 10), {"height": [170.5, 170.5, None], "mass": [80, 80, None],
                                                 "d_wrist": [5.3, 5.3, None], "waist": [90, 90, None]}, id=3)
        f = AssessmentForm(patient(), None, previous=prev)
        self.assertEqual(f.text("height", 0), "170,5")
        self.assertEqual(f.text("d_wrist", 1), "5,3")
        self.assertEqual(f.text("mass", 0), "")                    # peso e perímetros não são copiados
        self.assertEqual(f.text("waist", 0), "")
        self.assertEqual(sorted(f.prefilled), ["Estatura", "Punho"])

    def test_editing_existing_does_not_prefill(self):
        prev = Assessment(1, date(2025, 1, 10), {"height": [170, 170, None]})
        cur = Assessment(1, date(2025, 2, 10), {"mass": [80, 80, None]}, id=4)
        f = AssessmentForm(patient(), cur, previous=prev)
        self.assertEqual(f.text("height", 0), "")
        self.assertEqual(f.prefilled, [])
