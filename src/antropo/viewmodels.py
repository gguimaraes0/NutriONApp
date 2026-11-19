"""Lógica das telas, sem Qt: interpretação do que o usuário digita, erro técnico ao vivo,
aviso de 3ª medida e prévia dos resultados. Fica separada para ser testada fora da janela."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

from .calc import LIMIT_PCT, MEASURE_KEYS, Consolidated, Results, consolidate
from .db import Assessment, Patient
from .services import evaluate

# (título do grupo, [(chave, rótulo, unidade)])
MEASURE_GROUPS: List[Tuple[str, List[Tuple[str, str, str]]]] = [
    ("Medidas básicas", [("mass", "Massa corporal", "kg"), ("height", "Estatura", "cm"),
                         ("sitting_height", "Estatura sentada", "cm"), ("arm_span", "Envergadura", "cm")]),
    ("Perímetros", [("arm_relaxed", "Braço relaxado", "cm"), ("arm_flexed", "Braço contraído", "cm"),
                    ("waist", "Cintura", "cm"), ("hip", "Quadril", "cm"),
                    ("thigh", "Coxa", "cm"), ("calf", "Panturrilha", "cm")]),
    ("Dobras cutâneas", [("sf_triceps", "Tríceps", "mm"), ("sf_subscapular", "Subescapular", "mm"),
                         ("sf_biceps", "Bíceps", "mm"), ("sf_iliac", "Axilar média/ilíaca", "mm"),
                         ("sf_supraspinal", "Supraespinal", "mm"), ("sf_abdominal", "Abdominal", "mm"),
                         ("sf_thigh", "Coxa", "mm"), ("sf_calf", "Panturrilha", "mm")]),
    ("Diâmetros ósseos", [("d_humerus", "Úmero", "cm"), ("d_wrist", "Punho", "cm"), ("d_femur", "Fêmur", "cm")]),
]
LABELS: Dict[str, str] = {k: f"{g}: {l}" if g in ("Dobras cutâneas",) else l
                          for g, items in MEASURE_GROUPS for k, l, _ in items}
assert {k for _, items in MEASURE_GROUPS for k, _, _ in items} == set(MEASURE_KEYS)

# medidas que quase nunca mudam entre consultas: a nova avaliação já vem com elas da anterior
STABLE_KEYS = ("height", "sitting_height", "arm_span", "d_humerus", "d_wrist", "d_femur")

# mínimo para calcular a prévia
_REQUIRED_FOR_PREVIEW = ("mass", "height")


def parse_number(text: str) -> Optional[float]:
    """'72,5' ou '72.5' -> 72.5; vazio -> None; lixo -> ValueError."""
    t = (text or "").strip().replace(",", ".")
    if not t:
        return None
    n = float(t)                      # ValueError se não for número
    if n != n or not 0 < n < 1000:
        raise ValueError("fora do intervalo")
    return n


# faixas plausíveis (amplas, para crianças e adultos); fora delas o programa só pede para conferir
PLAUSIBLE: Dict[str, Tuple[float, float]] = {
    "mass": (2, 300), "height": (40, 230), "sitting_height": (30, 130), "arm_span": (40, 250),
    "arm_relaxed": (8, 70), "arm_flexed": (8, 70), "waist": (30, 200), "hip": (30, 200), "thigh": (15, 100),
    "calf": (10, 70), "sf_triceps": (1, 80), "sf_subscapular": (1, 80), "sf_biceps": (1, 80), "sf_iliac": (1, 80),
    "sf_supraspinal": (1, 80), "sf_abdominal": (1, 80), "sf_thigh": (1, 80), "sf_calf": (1, 80),
    "d_humerus": (3, 12), "d_wrist": (2, 10), "d_femur": (5, 15),
}


@dataclass
class RowStatus:
    consolidated: Consolidated
    invalid: List[int]                # índices (0-2) com texto inválido
    needs_third: bool                 # erro acima do limite e 3ª medida ainda vazia
    message: str                      # texto curto para mostrar ao lado do campo
    unusual: List[int] = field(default_factory=list)   # índices com valor fora da faixa plausível


class AssessmentForm:
    """Estado do formulário de avaliação. A tela chama `set` a cada digitação e lê `status`/`preview`."""

    def __init__(self, patient: Patient, assessment: Optional[Assessment] = None, default_equation: str = "guedes",
                 default_target: float = 20.0, previous: Optional[Assessment] = None):
        self.patient = patient
        self.prefilled: List[str] = []
        self.date: Optional[date] = assessment.date if assessment else date.today()
        self.equation = assessment.equation if assessment else default_equation
        self.target_fat_pct = assessment.target_fat_pct if assessment else default_target
        self.notes = assessment.notes if assessment else ""
        self.guidance = assessment.guidance if assessment else ""
        self.next_visit: Optional[date] = assessment.next_visit if assessment else None
        self._text: Dict[str, List[str]] = {k: ["", "", ""] for k in MEASURE_KEYS}
        for k, vals in (assessment.measures if assessment else {}).items():
            for i, v in enumerate(vals[:3]):
                self._text[k][i] = "" if v is None else f"{v:g}".replace(".", ",")
        if previous is not None and assessment is None:           # nova avaliação: copia as medidas estáveis
            for k in STABLE_KEYS:
                vals = previous.measures.get(k)
                if vals and any(v is not None for v in vals):
                    for i, v in enumerate(vals[:3]):
                        self._text[k][i] = "" if v is None else f"{v:g}".replace(".", ",")
                    self.prefilled.append(LABELS[k])

    # ---- entrada
    def set(self, key: str, index: int, text: str) -> None:
        self._text[key][index] = text

    def text(self, key: str, index: int) -> str:
        return self._text[key][index]

    # ---- leitura
    def _values(self, key: str) -> Tuple[List[Optional[float]], List[int]]:
        vals: List[Optional[float]] = []
        bad: List[int] = []
        for i, t in enumerate(self._text[key]):
            try:
                vals.append(parse_number(t))
            except ValueError:
                vals.append(None)
                bad.append(i)
        return vals, bad

    def status(self, key: str) -> RowStatus:
        vals, bad = self._values(key)
        c = consolidate(vals[0], vals[1], vals[2], LIMIT_PCT[key])
        needs = c.needs_third and vals[2] is None
        if bad:
            msg = "valor inválido"
        elif c.error_pct is None:
            msg = ""
        elif needs:
            msg = f"erro {c.error_pct * 100:+.1f}%: faça a 3ª medida".replace(".", ",")
        else:
            msg = f"erro {c.error_pct * 100:+.1f}%".replace(".", ",")
        lo, hi = PLAUSIBLE[key]
        unusual = [i for i, v in enumerate(vals) if v is not None and not lo <= v <= hi]
        if unusual and not bad:
            msg = f"valor incomum: confira (esperado {lo:g} a {hi:g})"
        return RowStatus(c, bad, needs, msg, unusual)

    def pending_third(self) -> List[str]:
        """Rótulos das medidas que ainda pedem 3ª coleta."""
        return [LABELS[k] for k in MEASURE_KEYS if self.status(k).needs_third]

    def unusual_values(self) -> List[str]:
        """Rótulos das medidas com valor fora da faixa plausível (não impede salvar)."""
        return [LABELS[k] for k in MEASURE_KEYS if self.status(k).unusual]

    def errors(self) -> List[str]:
        """Problemas que impedem salvar."""
        out = []
        if self.date is None:
            out.append("Informe a data da avaliação")
        elif self.date <= self.patient.birth_date:
            out.append("A data da avaliação deve ser posterior ao nascimento")
        elif self.date > date.today():
            out.append("A data da avaliação não pode estar no futuro")
        for k in MEASURE_KEYS:
            if self.status(k).invalid:
                out.append(f"{LABELS[k]}: valor inválido")
        return out

    def measures(self) -> Dict[str, List[Optional[float]]]:
        """Só as medidas preenchidas, no formato do banco."""
        out = {}
        for k in MEASURE_KEYS:
            vals, _ = self._values(k)
            if any(v is not None for v in vals):
                out[k] = vals
        return out

    def to_assessment(self, assessment_id: Optional[int] = None) -> Assessment:
        if self.errors():
            raise ValueError("; ".join(self.errors()))
        return Assessment(self.patient.id, self.date, self.measures(), self.equation, self.target_fat_pct,
                          self.notes, assessment_id, guidance=self.guidance, next_visit=self.next_visit)

    def preview(self) -> Optional[Results]:
        """Resultados ao vivo; None enquanto faltar o básico (data, massa ou estatura)."""
        if self.errors():
            return None
        m = self.measures()
        for k in _REQUIRED_FOR_PREVIEW:
            if self.status(k).consolidated.final is None:
                return None
        try:
            return evaluate(self.patient, Assessment(self.patient.id, self.date, m, self.equation,
                                                     self.target_fat_pct))
        except Exception:               # prévia nunca deve derrubar a tela
            return None


# ---------------------------------------------------------------- tabelas de exibição
from .report.pdf import fmt, fmt_date, fmt_diff, fmt_range  # noqa: E402
from .services import HistoryEntry  # noqa: E402

# (rótulo, função, casas decimais, é % em fração?)
SUMMARY_ROWS = [
    ("Massa corporal (kg)", lambda r: r.measures["mass"].final, 1, False),
    ("Estatura (cm)", lambda r: r.measures["height"].final, 1, False),
    ("IMC (kg/m²)", lambda r: r.bmi, 1, False),
    ("Cintura (cm)", lambda r: r.measures["waist"].final, 1, False),
    ("Razão cintura-estatura", lambda r: r.waist_height_ratio, 2, False),
    ("% de gordura", lambda r: r.fat_pct, 1, True),
    ("Massa gorda (kg)", lambda r: r.fat_mass, 1, False),
    ("Massa magra (kg)", lambda r: r.lean_mass, 1, False),
    ("Soma de 6 dobras (mm)", lambda r: r.sum6_skinfolds, 0, False),
    ("Massa muscular (kg)", lambda r: r.muscle_mass, 1, False),
    ("Massa óssea (kg)", lambda r: r.bone_mass, 1, False),
    ("Índice músculo-ósseo", lambda r: r.muscle_bone_index, 2, False),
    ("Endomorfia", lambda r: r.endomorphy, 1, False),
    ("Mesomorfia", lambda r: r.mesomorphy, 1, False),
    ("Ectomorfia", lambda r: r.ectomorphy, 1, False),
    ("Índice córmico", lambda r: r.cormic_index, 1, False),
    ("Envergadura / estatura (%)", lambda r: r.arm_span_index, 1, False),
    ("Índice de robustez", lambda r: r.robustness_index, 1, False),
]


def _val(fn, r: Optional[Results]):
    if r is None:
        return None
    try:
        return fn(r)
    except (KeyError, TypeError):
        return None


def comparison_table(cur: Results, prev: Optional[Results]) -> List[Tuple[str, str, str, str]]:
    """Linhas (rótulo, anterior, atual, diferença) para a tela de avaliação."""
    rows = []
    for label, fn, nd, pct in SUMMARY_ROWS:
        a, b = _val(fn, prev), _val(fn, cur)
        d = None if a is None or b is None else b - a
        rows.append((label, fmt(a, nd, pct), fmt(b, nd, pct), fmt_diff(d, nd, pct) if prev is not None else "-"))
    return rows


LONGITUDINAL_COLUMNS = [("Massa (kg)", SUMMARY_ROWS[0]), ("% gordura", SUMMARY_ROWS[5]),
                        ("Massa gorda (kg)", SUMMARY_ROWS[6]), ("Massa muscular (kg)", SUMMARY_ROWS[9]),
                        ("Cintura (cm)", SUMMARY_ROWS[3]), ("Soma 6 dobras (mm)", SUMMARY_ROWS[8])]


def longitudinal_table(entries: List[HistoryEntry]) -> Tuple[List[str], List[List[str]]]:
    """Cabeçalhos e linhas (Av., data, colunas...) da aba Longitudinal."""
    headers = ["Av.", "Data"] + [name for name, _ in LONGITUDINAL_COLUMNS]
    rows = [[f"Av.{e.number}", fmt_date(e.assessment.date)] +
            [fmt(_val(spec[1], e.results), spec[2], spec[3]) for _, spec in LONGITUDINAL_COLUMNS] for e in entries]
    return headers, rows


def patient_subtitle(patient: Patient, on: Optional[date] = None) -> str:
    from .services import age_at
    on = on or date.today()
    sex = "Masculino" if patient.sex == "M" else "Feminino"
    parts = [sex, f"{int(age_at(patient.birth_date, on))} anos"]
    if patient.athlete:
        parts.append(f"Atleta ({patient.sport})" if patient.sport else "Atleta")
    if patient.company:
        parts.append(patient.company)
    return "  ·  ".join(parts)


# ---------------------------------------------------------------- gráficos da aba Longitudinal
CHART_SPECS = [("Massa corporal (kg)", SUMMARY_ROWS[0]), ("% de gordura", SUMMARY_ROWS[5]),
               ("Massa muscular (kg)", SUMMARY_ROWS[9]), ("Cintura (cm)", SUMMARY_ROWS[3])]


def chart_series(entries: List[HistoryEntry]) -> List[Tuple[str, List[str], List[Optional[float]], int]]:
    """(título, rótulos do eixo X, valores, casas decimais) de cada gráfico. % de gordura vem em pontos percentuais."""
    labels = [f"Av.{e.number}" for e in entries]
    out = []
    for title, (_, fn, nd, pct) in CHART_SPECS:
        vals = [_val(fn, e.results) for e in entries]
        out.append((title, labels, [None if v is None else (v * 100 if pct else v) for v in vals], nd))
    return out
