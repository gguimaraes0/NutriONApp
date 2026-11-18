"""Gera os "gabaritos" (golden files) a partir da planilha original.

Para cada cenário, copia a aba Av.1, grava as medidas, recalcula com o LibreOffice
e salva as saídas em tests/golden/golden.json. Os testes do motor comparam o
resultado do Python com esses valores, célula a célula.

Uso:  python tools/make_golden.py caminho/da/planilha.xlsx
Requer LibreOffice. Rode só quando a planilha ou os cenários mudarem.
"""
import datetime as dt
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook

RECALC_DIR = "/mnt/skills/public/xlsx"  # onde está scripts/recalc.py

ROWS = {"mass": 10, "height": 11, "sitting_height": 12, "arm_span": 13, "arm_relaxed": 15, "arm_flexed": 16,
        "waist": 17, "hip": 18, "thigh": 19, "calf": 20, "sf_triceps": 22, "sf_subscapular": 23, "sf_biceps": 24,
        "sf_iliac": 25, "sf_supraspinal": 26, "sf_abdominal": 27, "sf_thigh": 28, "sf_calf": 29,
        "d_humerus": 31, "d_wrist": 32, "d_femur": 33}

# Medidas reais da planilha (Av.1, Av.2, Av.3). O nome do paciente não é guardado.
GUSTAVO = {
    1: dict(mass=87.1, height=170.5, arm_relaxed=33.5, arm_flexed=36.5, waist=91, hip=101, thigh=59.5, calf=39.5,
            sf_triceps=9, sf_subscapular=17, sf_biceps=8, sf_iliac=29, sf_supraspinal=23, sf_abdominal=41,
            sf_thigh=22, sf_calf=19, d_humerus=6.8, d_wrist=5.3, d_femur=10.2),
    2: dict(mass=85.5, height=170.5, arm_relaxed=34.2, arm_flexed=37.5, waist=88, hip=101, thigh=59, calf=39.3,
            sf_triceps=9, sf_subscapular=16, sf_biceps=8, sf_iliac=25, sf_supraspinal=19, sf_abdominal=36,
            sf_thigh=20, sf_calf=19, d_humerus=6.8, d_wrist=5.3, d_femur=10.2),
    3: dict(mass=83.3, height=170.5, arm_relaxed=33, arm_flexed=36.2, waist=85, hip=100, thigh=58.5, calf=38.5,
            sf_triceps=6, sf_subscapular=14, sf_biceps=8, sf_iliac=26, sf_supraspinal=18, sf_abdominal=35,
            sf_thigh=18, sf_calf=16, d_humerus=6.8, d_wrist=5.3, d_femur=10.2),
}


def pairs(d):
    return {k: (v, v, None) for k, v in d.items()}


# Medidas SINTÉTICAS (não são de paciente real): sexo feminino, tronco, envergadura e 3ª medida.
FEM = pairs(dict(mass=62.4, height=164.0, sitting_height=85.5, arm_span=165.5, arm_relaxed=27.5, arm_flexed=29.0,
                 waist=72, hip=98, thigh=55, calf=35, sf_triceps=18, sf_subscapular=14, sf_biceps=9, sf_iliac=20,
                 sf_supraspinal=12, sf_abdominal=22, sf_thigh=26, sf_calf=15, d_humerus=5.9, d_wrist=4.9,
                 d_femur=9.1))
THIRD = pairs(dict(GUSTAVO[2]))
THIRD["sf_triceps"] = (10, 12, 11)
THIRD["sf_abdominal"] = (36, 41, 38)
THIRD["mass"] = (85.5, 86.9, 86.0)
THIRD["waist"] = (88, 88.4, 88.2)
THIRD["sitting_height"] = (92.0, 92.0, None)
THIRD["arm_span"] = (171.0, 171.4, None)

DATES = (dt.datetime(1990, 1, 1), dt.datetime(2025, 1, 1))  # ~35 anos
SCEN = [
    dict(id="g1_idade0", sex=1, eth=0, dates=False, m=pairs(GUSTAVO[1])),
    dict(id="g2_idade0", sex=1, eth=0, dates=False, m=pairs(GUSTAVO[2])),
    dict(id="g3_idade0", sex=1, eth=0, dates=False, m=pairs(GUSTAVO[3])),
    dict(id="g1_idade35", sex=1, eth=0, dates=True, m=pairs(GUSTAVO[1])),
    dict(id="g3_idade35", sex=1, eth=0, dates=True, m=pairs(GUSTAVO[3])),
    dict(id="g1_negro", sex=1, eth=1, dates=True, m=pairs(GUSTAVO[1])),
    dict(id="g1_asiatico", sex=1, eth=-2, dates=True, m=pairs(GUSTAVO[1])),
    dict(id="fem_idade30", sex=0, eth=0, dates=True, m=FEM, birth=dt.datetime(1995, 1, 1)),
    dict(id="m_terceira", sex=1, eth=0, dates=True, m=THIRD),
]
OUT = ["J3", "I10", "I11", "I12", "I13", "I15", "I16", "I17", "I18", "I19", "I20", "I22", "I23", "I24", "I25",
       "I26", "I27", "I28", "I29", "I31", "I32", "I33", "E10", "E22", "E23", "E27", "F10", "F22", "F23", "F27",
       "W2", "W3", "W5", "W6", "W8", "W9", "W10", "W15", "Z15", "W16", "C67", "N22", "T23", "T32", "S44", "S45",
       "S46", "W33", "W35", "W37", "X40", "X41", "W40", "W41", "W42", "W43", "W44", "D37", "D38", "C71", "F71",
       "E57", "G57", "E69", "G69", "C58", "C60", "C61", "C62", "L21", "AA33", "AC33", "AA35", "AC35", "AA37", "AC37",
       "I51", "W61", "W64", "W67"]
OUT += [f"D{r}" for r in range(42, 52)] + [f"H{r}" for r in range(42, 52)]


def run(xlsx, sc, tmp):
    wb = load_workbook(xlsx)
    for n in wb.sheetnames:
        if n != "Av.1":
            del wb[n]
    ws = wb["Av.1"]
    ws["F2"], ws["H2"] = sc["sex"], sc["eth"]
    if sc["dates"]:
        ws["C3"], ws["G3"] = sc.get("birth", DATES[0]), DATES[1]
    ws["A53"], ws["E53"] = "Guedes", "Guedes"
    for k, r in ROWS.items():
        for col, v in zip((3, 4, 8), sc["m"].get(k, (None, None, None))):
            ws.cell(r, col).value = v
    p = Path(tmp) / f"{sc['id']}.xlsx"
    wb.save(p)
    subprocess.run([sys.executable, "scripts/recalc.py", str(p), "180"], cwd=RECALC_DIR,
                   check=True, capture_output=True)
    v = load_workbook(p, data_only=True)["Av.1"]
    return {c: (v[c].value.isoformat() if hasattr(v[c].value, "isoformat") else v[c].value) for c in OUT}


if __name__ == "__main__":
    xlsx = sys.argv[1]
    res = []
    with tempfile.TemporaryDirectory() as tmp:
        for sc in SCEN:
            out = run(xlsx, sc, tmp)
            res.append(dict(id=sc["id"], sex=sc["sex"], ethnicity=sc["eth"],
                            measures={k: list(v) for k, v in sc["m"].items()}, expected=out))
            print("ok", sc["id"], flush=True)
    dest = Path(__file__).parent.parent / "tests" / "golden" / "golden.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
