import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pypdf import PdfReader

from antropo.db import Assessment, Patient, Repository, connect
from antropo.report import safe_filename
from antropo.calc import references
from antropo.report.export import export_longitudinal, export_patient_report, export_report
from antropo.report import patient as pat, somatochart
from antropo.report.pdf import fmt, fmt_diff
from antropo.settings import Settings

G = {s["id"]: s["measures"] for s in json.loads(
    (Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))}


class FormatTest(unittest.TestCase):
    def test_fmt(self):
        self.assertEqual(fmt(83.33), "83,3")
        self.assertEqual(fmt(0.2186, 1, pct=True), "21,9")
        self.assertEqual(fmt(None), "-")

    def test_diff_sign_and_negative_zero(self):
        self.assertEqual(fmt_diff(-2.2), "-2,2")
        self.assertEqual(fmt_diff(0.14), "+0,1")
        self.assertEqual(fmt_diff(-0.04), "0,0")      # nunca "-0,0"
        self.assertEqual(fmt_diff(-0.0061, 1, pct=True), "-0,6")
        self.assertEqual(fmt_diff(None), "-")

    def test_safe_filename(self):
        self.assertEqual(safe_filename('Ana: "A/B" <1>?'), "Ana AB 1")
        self.assertEqual(safe_filename("   "), "relatorio")
        self.assertEqual(safe_filename("nome."), "nome")


class ExportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.repo = Repository(connect(":memory:"))
        self.p = self.repo.add_patient(Patient("Gustavo G.", "M", date(1990, 1, 1)))
        self.ids = [self.repo.add_assessment(Assessment(self.p.id, d, G[k])).id for k, d in
                    (("g1_idade35", date(2025, 1, 10)), ("g2_idade0", date(2025, 3, 10)),
                     ("g3_idade35", date(2025, 5, 10)))]
        self.s = Settings(professional_name="Fulano", reports_dir=str(self.dir), report_summary_page=False)

    def tearDown(self):
        self.tmp.cleanup()

    def text(self, path, pages=1):
        r = PdfReader(str(path))
        self.assertEqual(len(r.pages), pages)
        return "\n".join(pg.extract_text() for pg in r.pages)

    def test_report_with_previous_has_values(self):
        path = export_report(self.repo, self.s, self.ids[2])
        self.assertEqual(path.name, "Gustavo G. - Av3 - 2025-05-10.pdf")
        t = self.text(path)
        for expected in ("Gustavo G.", "Av.2", "Av.3", "83,3", "85,5", "21,9", "22,5", "Guedes", "Fulano"):
            self.assertIn(expected, t)

    def test_first_assessment_has_no_previous(self):
        t = self.text(export_report(self.repo, self.s, self.ids[0]))
        self.assertIn("Primeira avaliação", t)
        self.assertIn("87,1", t)

    def test_compare_with_chosen_base(self):
        t = self.text(export_report(self.repo, self.s, self.ids[2], base_assessment_id=self.ids[0]))
        self.assertIn("Av.1", t)
        self.assertIn("-3,8", t)           # 83,3 - 87,1

    def test_never_overwrites(self):
        a = export_report(self.repo, self.s, self.ids[2])
        b = export_report(self.repo, self.s, self.ids[2])
        self.assertNotEqual(a, b)
        self.assertTrue(a.exists() and b.exists())
        self.assertIn("(2)", b.name)

    def test_invalid_base(self):
        with self.assertRaises(ValueError):
            export_report(self.repo, self.s, self.ids[2], base_assessment_id=self.ids[2])
        with self.assertRaises(ValueError):
            export_report(self.repo, self.s, 9999)

    def test_missing_measures_still_generates(self):
        a = self.repo.add_assessment(Assessment(self.p.id, date(2025, 6, 1), {"mass": [80, 80], "height": [170, 170]}))
        t = self.text(export_report(self.repo, self.s, a.id))
        self.assertIn("80,0", t)
        self.assertIn("Meta indisponível", t)

    def test_invalid_logo_does_not_break(self):
        bad = self.dir / "logo.png"
        bad.write_bytes(b"nao e imagem")
        self.s.logo_path = str(bad)
        self.assertTrue(export_report(self.repo, self.s, self.ids[2]).exists())

    def test_female_patient_and_custom_theme(self):
        f = self.repo.add_patient(Patient("Maria Á. Ção", "F", date(1995, 1, 1)))
        a = self.repo.add_assessment(Assessment(f.id, date(2025, 1, 1), G["fem_idade30"], equation="guedes"))
        s = Settings(theme="grafite", custom_accent="#336699", reports_dir=str(self.dir))
        t = self.text(export_report(self.repo, s, a.id))
        self.assertIn("Feminino", t)
        self.assertIn("Maria Á. Ção", t)

    def test_proportions_block_shown_with_sitting_height_and_arm_span(self):
        a = self.repo.add_assessment(Assessment(self.p.id, date(2025, 6, 1), G["m_terceira"]))
        t = self.text(export_report(self.repo, self.s, a.id))
        self.assertIn("Índice córmico", t)
        self.assertIn("robustez", t)

    def test_summary_page_with_three_assessments(self):
        self.s.report_summary_page = True
        t = self.text(export_report(self.repo, self.s, self.ids[2]), pages=2)
        self.assertIn("RESUMO DA EVOLUÇÃO", t)
        self.assertIn("Desde a avaliação anterior (Av.2", t)
        self.assertIn("Desde a primeira avaliação (Av.1", t)
        self.assertIn("Inicial", t)
        self.assertIn("-3,8", t)                         # 83,3 - 87,1 (inicial -> atual)

    def test_summary_page_two_assessments_has_no_initial_column(self):
        self.s.report_summary_page = True
        t = self.text(export_report(self.repo, self.s, self.ids[1]), pages=2)
        self.assertNotIn("Desde a primeira avaliação", t)
        self.assertNotIn("Dif. inicial", t)

    def test_first_assessment_never_has_summary_page(self):
        self.s.report_summary_page = True
        self.text(export_report(self.repo, self.s, self.ids[0]), pages=1)

    def test_summary_can_be_turned_off(self):
        self.s.report_summary_page = False
        self.text(export_report(self.repo, self.s, self.ids[2]), pages=1)

    def test_longitudinal_two_pages_and_subset(self):
        r = PdfReader(str(export_longitudinal(self.repo, self.s, self.p.id)))
        self.assertEqual(len(r.pages), 2)
        self.assertIn("LONGITUDINAL", r.pages[0].extract_text())
        sub = export_longitudinal(self.repo, self.s, self.p.id, assessment_ids=self.ids[:2])
        self.assertIn("2 avaliações", PdfReader(str(sub)).pages[0].extract_text())

    def test_longitudinal_single_assessment_and_errors(self):
        o = self.repo.add_patient(Patient("Novo", "F", date(1995, 1, 1)))
        with self.assertRaises(ValueError):
            export_longitudinal(self.repo, self.s, o.id)
        self.repo.add_assessment(Assessment(o.id, date(2025, 1, 1), G["fem_idade30"]))
        self.assertTrue(export_longitudinal(self.repo, self.s, o.id).exists())
        with self.assertRaises(ValueError):
            export_longitudinal(self.repo, self.s, o.id, assessment_ids=self.ids)
        with self.assertRaises(ValueError):
            export_longitudinal(self.repo, self.s, 9999)


class ClassificationTest(unittest.TestCase):
    def test_cormic_and_span(self):
        self.assertEqual(references.cormic_class(50.9, "M"), "short_trunk")
        self.assertEqual(references.cormic_class(53.0, "M"), "proportional")
        self.assertEqual(references.cormic_class(54.2, "F"), "long_trunk")
        self.assertEqual(references.arm_span_class(100), "equal")
        self.assertEqual(references.arm_span_class(99.9), "smaller")
        self.assertIsNone(references.arm_span_class(None))


class PatientReportTest(ExportTest):
    """Relatório para o paciente: visual, simples e sem termos técnicos."""

    def test_patient_report_values_and_plain_language(self):
        path = export_patient_report(self.repo, self.s, self.ids[2])
        self.assertIn("paciente", path.name)
        t = self.text(path, pages=2)
        self.assertIn("SUAS MEDIDAS", t)
        self.assertIn("Cintura", t)
        for expected in ("Gustavo G.", "83,3", "Gordura corporal", "Sua meta", "Em resumo", "Fulano"):
            self.assertIn(expected, t)
        for jargon in ("Endomorfia", "Mesomorfia", "escore-z", "Escore", "dobras", "Dobras", "somatotipo"):
            self.assertNotIn(jargon, t)

    def test_patient_report_first_assessment(self):
        t = self.text(export_patient_report(self.repo, self.s, self.ids[0]), pages=2)
        self.assertIn("primeira avaliação", t)
        self.assertIn("ponto de partida", t)

    def test_messages_are_short_and_positive(self):
        from antropo.services import history
        h = history(self.repo, self.p.id)
        msgs = pat.friendly_messages(h[2].results, h[1].results)
        self.assertTrue(1 <= len(msgs) <= 4)
        self.assertIn("1,0 kg de gordura", msgs[0])
        self.assertEqual(len(pat.friendly_messages(h[0].results, None)) >= 1, True)

    def test_guidance_and_return_date_in_patient_report(self):
        a = self.repo.get_assessment(self.ids[2])
        a.guidance = "Beba mais água e mantenha o treino de força."
        a.next_visit = date(2025, 6, 10)
        self.repo.update_assessment(a)
        t = self.text(export_patient_report(self.repo, self.s, self.ids[2]), pages=2)
        self.assertIn("Orientações do seu profissional", t)
        self.assertIn("Beba mais água", t)
        self.assertIn("Próximo retorno: 10/06/2025", t)
        again = self.repo.get_assessment(self.ids[2])
        self.assertEqual((again.guidance, again.next_visit), (a.guidance, a.next_visit))

    def test_total_since_first_assessment_message(self):
        from antropo.services import history
        h = history(self.repo, self.p.id)
        msgs = pat.friendly_messages(h[2].results, h[1].results, h[0].results)
        self.assertTrue(any("primeira avaliação" in m and "3,8 kg" in m for m in msgs), msgs)

    def test_somatochart_outline_is_closed_curve_inside_axes(self):
        pts = somatochart.outline_points()
        self.assertGreater(len(pts), 60)
        for x, y in pts:
            self.assertTrue(somatochart.XMIN <= x <= somatochart.XMAX and somatochart.YMIN <= y <= somatochart.YMAX)
        self.assertGreater(max(y for _, y in pts), 14)          # topo = mesomorfia


if __name__ == "__main__":
    unittest.main()
