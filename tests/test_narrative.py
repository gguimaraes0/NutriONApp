import unittest
from datetime import date

from antropo import services
from antropo.db import Assessment, Patient, Repository, connect
from antropo.report.narrative import build_narrative

BASE = {"height": [170, 170], "d_wrist": [5.3, 5.3], "d_femur": [10, 10], "d_humerus": [6.8, 6.8]}


def entries(*specs):
    repo = Repository(connect(":memory:"))
    p = repo.add_patient(Patient("T", "M", date(1990, 1, 1)))
    for d, mass, waist, sf in specs:
        m = dict(BASE, mass=[mass, mass], waist=[waist, waist], arm_relaxed=[33, 33], arm_flexed=[36, 36],
                 thigh=[58, 58], calf=[38, 38])
        for k in ("sf_triceps", "sf_subscapular", "sf_biceps", "sf_iliac", "sf_supraspinal", "sf_abdominal",
                  "sf_thigh", "sf_calf"):
            m[k] = [sf, sf]
        repo.add_assessment(Assessment(p.id, d, m))
    return services.history(repo, p.id)


class NarrativeTest(unittest.TestCase):
    def test_no_previous_no_text(self):
        e = entries((date(2025, 1, 1), 80, 90, 15))
        self.assertEqual(build_narrative(e[0], None), [])

    def test_weight_and_fat_loss_reading(self):
        e = entries((date(2025, 1, 1), 90, 95, 25), (date(2025, 3, 1), 85, 90, 18))
        sections = build_narrative(e[1], e[0])
        text = " ".join(" ".join(b) for _, b in sections)
        self.assertIn("diminuiu 5,0 kg (de 90,0 para 85,0 kg)", text)
        self.assertIn("A circunferência da cintura diminuiu 5 cm", text)
        self.assertIn("O percentual de gordura caiu", text)
        self.assertEqual(sections[0][0], "Desde a avaliação anterior (Av.1, 01/01/2025)")

    def test_stable_values(self):
        e = entries((date(2025, 1, 1), 80, 90, 15), (date(2025, 3, 1), 80.05, 90, 15))
        text = " ".join(" ".join(b) for _, b in build_narrative(e[1], e[0]))
        self.assertIn("Sua massa corporal se manteve em 80,0 kg", text)

    def test_since_start_only_when_distinct(self):
        e = entries((date(2025, 1, 1), 90, 95, 25), (date(2025, 2, 1), 88, 93, 22), (date(2025, 3, 1), 85, 90, 18))
        titles = [t for t, _ in build_narrative(e[2], e[1], e[0])]
        self.assertTrue(any(t.startswith("Desde a primeira avaliação (Av.1") for t in titles))
        titles = [t for t, _ in build_narrative(e[1], e[0], e[0])]          # inicial == anterior: não repete
        self.assertFalse(any(t.startswith("Desde a primeira") for t in titles))

    def test_status_mentions_reference_and_goal(self):
        e = entries((date(2025, 1, 1), 90, 95, 25), (date(2025, 3, 1), 85, 90, 18))
        text = " ".join(" ".join(b) for t, b in build_narrative(e[1], e[0]) if t == "Onde você está agora")
        self.assertIn("faixa de referência", text)
        self.assertRegex(text, "meta")


if __name__ == "__main__":
    unittest.main()
