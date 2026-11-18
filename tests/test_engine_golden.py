"""Compara o motor Python com os valores calculados pela planilha original (gabaritos)."""
import json
import math
import unittest
from pathlib import Path

from antropo.calc import Subject, compute

GOLDEN = json.loads((Path(__file__).parent / "golden" / "golden.json").read_text(encoding="utf-8"))

FINAL = {"I10": "mass", "I11": "height", "I12": "sitting_height", "I13": "arm_span", "I15": "arm_relaxed",
         "I16": "arm_flexed", "I17": "waist", "I18": "hip", "I19": "thigh", "I20": "calf", "I22": "sf_triceps",
         "I23": "sf_subscapular", "I24": "sf_biceps", "I25": "sf_iliac", "I26": "sf_supraspinal",
         "I27": "sf_abdominal", "I28": "sf_thigh", "I29": "sf_calf", "I31": "d_humerus", "I32": "d_wrist",
         "I33": "d_femur"}
ERROR = {"E10": "mass", "E22": "sf_triceps", "E23": "sf_subscapular", "E27": "sf_abdominal"}
THIRD = {"F10": "mass", "F22": "sf_triceps", "F23": "sf_subscapular", "F27": "sf_abdominal"}
RESULT = {"W2": "bmi", "W3": "waist_height_ratio", "W5": "fat_mass", "W6": "lean_mass", "W8": "trunk_skinfolds",
          "W9": "arm_skinfolds", "W10": "leg_skinfolds", "W15": "muscle_mass", "Z15": "muscle_pct",
          "W16": "bone_mass", "C67": "muscle_bone_index", "N22": "sum6_skinfolds", "T23": "z_sum6",
          "T32": "z_muscle", "S44": "z_lean_arm", "S45": "z_lean_thigh", "S46": "z_lean_calf", "W33": "lean_arm",
          "W35": "lean_thigh", "W37": "lean_calf", "AA33": "z_lean_arm_br", "AC33": "z_lean_arm_br",
          "AA35": "z_lean_thigh_br", "AC35": "z_lean_thigh_br", "AA37": "z_lean_calf_br", "AC37": "z_lean_calf_br",
          "X41": "hwr", "W40": "endomorphy", "W41": "mesomorphy", "W42": "ectomorphy", "W43": "soma_x",
          "W44": "soma_y", "D37": "cormic_index", "D38": "arm_span_index", "C71": "robustness_index",
          "C58": "fat_mass", "C60": "target_body_mass", "C61": "fat_to_lose", "C62": "target_fat_mass",
          "L21": "fat_pct"}
# AA/AC: a planilha mostra os dois sexos lado a lado; só vale a coluna do sexo do avaliado
MALE_ONLY, FEMALE_ONLY = {"AA33", "AA35", "AA37"}, {"AC33", "AC35", "AC37"}
CLASS = {"Baixo": "low", "Moderado": "moderate", "Alto": "high", "Muito alto": "very_high"}
ROB = {"Baixo": "low", "Médio": "medium", "Elevado": "high"}
MALE_EQ = ["petroski", "guedes", "durnin", "withers", "reilly", "eston", "evans", "woolcott_bergman", "slaughter", "ripka"]
FEMALE_EQ = ["petroski", "guedes", "durnin", "withers", "anitelli", "rech", "evans", "woolcott_bergman", "slaughter",
             "cintra_andrade"]


def blank(v):
    return None if v in (None, "") else v


class GoldenTest(unittest.TestCase):
    def assertClose(self, got, want, msg):
        want = blank(want)
        if want is None:
            self.assertIsNone(got, msg)
        else:
            self.assertIsNotNone(got, msg)
            self.assertTrue(math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-9), f"{msg}: {got} != {want}")

    def test_all_scenarios(self):
        for sc in GOLDEN:
            with self.subTest(sc["id"]):
                sex = "M" if sc["sex"] == 1 else "F"
                exp = sc["expected"]
                age = exp["J3"] or 0
                res = compute(Subject(sex, age, sc["ethnicity"]), {k: tuple(v) for k, v in sc["measures"].items()})
                for cell, key in FINAL.items():
                    self.assertClose(res.measures[key].final, exp[cell], f"{sc['id']} {cell} final {key}")
                for cell, key in ERROR.items():
                    self.assertClose(res.measures[key].error_pct, exp[cell], f"{sc['id']} {cell}")
                for cell, key in THIRD.items():
                    self.assertEqual(res.measures[key].needs_third, exp[cell] == "Sim/Yes/Si", f"{sc['id']} {cell}")
                for cell, attr in RESULT.items():
                    if (cell in MALE_ONLY and sex != "M") or (cell in FEMALE_ONLY and sex != "F"):
                        continue
                    self.assertClose(getattr(res, attr), exp[cell], f"{sc['id']} {cell} {attr}")
                names, col = (MALE_EQ, "D") if sex == "M" else (FEMALE_EQ, "H")
                for i, name in enumerate(names):
                    self.assertClose(res.fat_pct_by_equation[name], exp[f"{col}{42 + i}"], f"{sc['id']} {name}")
                self.assertClose(res.fat_pct_reference[0], exp["E57"], "ref min")
                self.assertClose(res.fat_pct_reference[1], exp["G57"], "ref max")
                self.assertClose(res.muscle_bone_reference[0], exp["E69"], "mbi min")
                self.assertClose(res.muscle_bone_reference[1], exp["G69"], "mbi max")
                self.assertEqual(res.endomorphy_class, CLASS[exp["W61"]])
                self.assertEqual(res.mesomorphy_class, CLASS[exp["W64"]])
                self.assertEqual(res.ectomorphy_class, CLASS[exp["W67"]])
                self.assertEqual(res.robustness_class, ROB[exp["F71"]])


if __name__ == "__main__":
    unittest.main()
