"""Overall metrics agree with scikit-learn; calibration, agreement and citations
agree with hand calculations."""

import random

import pytest
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

from concordyn import evaluate
from concordyn.engine.agreement import fleiss_kappa, mean_pairwise_agreement
from concordyn.engine.calibration import ece
from concordyn.engine.citations import span_status
from concordyn.schemas.records import CitationSpan
from tests.conftest import rec


def _random_binary(seed, n=400):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        g = "yes" if rng.random() < 0.3 else "no"
        p = g if rng.random() < 0.8 else ("no" if g == "yes" else "yes")
        out.append(rec(f"r{i}", g, p, p=rng.random()))
    return out


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_binary_matches_sklearn(seed):
    records = _random_binary(seed)
    yt = [r["gold"]["label"] for r in records]
    yp = [r["final_output"]["label"] for r in records]
    o = evaluate(records, {"positive_label": "yes", "decimals": 12}).overall
    assert o.accuracy.value == pytest.approx(accuracy_score(yt, yp), abs=1e-12)
    assert o.precision.value == pytest.approx(precision_score(yt, yp, pos_label="yes"), abs=1e-12)
    assert o.recall.value == pytest.approx(recall_score(yt, yp, pos_label="yes"), abs=1e-12)
    assert o.f1 == pytest.approx(f1_score(yt, yp, pos_label="yes"), abs=1e-12)
    assert o.fnr.value == pytest.approx(1 - o.recall.value, abs=1e-12)


def test_multiclass_matches_sklearn():
    rng = random.Random(7)
    labels = ["a", "b", "c", "d"]
    records = []
    for i in range(300):
        g = rng.choice(labels)
        p = g if rng.random() < 0.6 else rng.choice(labels)
        records.append(rec(f"m{i}", g, p, conf=rng.random()))
    yt = [r["gold"]["label"] for r in records]
    yp = [r["final_output"]["label"] for r in records]
    o = evaluate(records, {"task_type": "multiclass", "decimals": 12}).overall
    assert o.accuracy.value == pytest.approx(accuracy_score(yt, yp), abs=1e-12)
    assert o.macro_precision == pytest.approx(precision_score(yt, yp, average="macro", zero_division=0), abs=1e-12)
    assert o.macro_recall == pytest.approx(recall_score(yt, yp, average="macro", zero_division=0), abs=1e-12)
    assert o.macro_f1 == pytest.approx(f1_score(yt, yp, average="macro", zero_division=0), abs=1e-12)


def test_ece_hand_calculation():
    # bin 9: mean 0.9, observed 0.5 -> |0.4| x 2/4 = 0.2
    # bin 1: mean 0.1, observed 0.0 -> |0.1| x 2/4 = 0.05
    assert ece([(0.9, 1), (0.9, 0), (0.1, 0), (0.1, 0)], 10) == pytest.approx(0.25)
    assert ece([(1.0, 1), (0.0, 0)], 10) == pytest.approx(0.0)  # p = 1.0 falls in the top bin


def test_calibration_flags_uninformative_runs():
    perfect = [rec(f"r{i}", "yes" if i % 3 == 0 else "no", "yes" if i % 3 == 0 else "no",
                   p=0.93 if i % 3 == 0 else 0.07) for i in range(150)]
    cal = evaluate(perfect, {"positive_label": "yes"}).calibration
    assert cal.available and not cal.informative
    assert any("No wrong answers" in n for n in cal.notes)
    assert any("distinct probability values" in n for n in cal.notes)


def test_bootstrap_is_deterministic():
    records = _random_binary(5)
    a = evaluate(records, {"positive_label": "yes"}).calibration.ece_ci
    b = evaluate(records, {"positive_label": "yes"}).calibration.ece_ci
    assert a == b and a.low <= a.high


def test_confidence_and_probability_are_derived_from_each_other():
    r = evaluate([rec("a", "yes", "no", conf=0.9), rec("b", "no", "no", p=0.2)],
                 {"positive_label": "yes", "calibration_bootstrap": 0})
    assert r.silent_failures.n_silent == 1           # "a": wrong with confidence 0.9
    assert r.silent_failures.by_kind == {"false_positive": 0, "false_negative": 1}
    assert r.calibration.n == 2                      # "a" gets p_positive 0.1 from its confidence


def test_fleiss_kappa_hand_calculation():
    # P_i = 1, 0, 1, 1 -> P_bar 0.75 ; p_a = 3/8, p_b = 5/8 -> P_e = 34/64
    items = [["a", "a"], ["a", "b"], ["b", "b"], ["b", "b"]]
    assert fleiss_kappa(items) == pytest.approx((0.75 - 34 / 64) / (1 - 34 / 64))
    assert mean_pairwise_agreement(items) == pytest.approx(0.75)
    assert fleiss_kappa([["a", "a"], ["a", "a"]]) is None  # chance agreement is 1: undefined


def test_gold_agreement_reports_disputed_records():
    records = [rec(f"r{i}", "yes", "yes") for i in range(10)] + [rec("x", "yes", "no"), rec("y", "no", "no")]
    for r in records:
        r["gold"]["annotations"] = [r["gold"]["label"]] * 3
    records[10]["gold"]["annotations"] = ["yes", "no", "no"]  # majority says "no", gold says "yes"
    ga = evaluate(records, {"positive_label": "yes", "calibration_bootstrap": 0}).gold_agreement
    assert ga.available and ga.n_records_with_annotations == 12
    assert ga.n_non_unanimous == 1 and ga.n_gold_differs_from_majority == 1
    assert ga.unanimous_only.accuracy.value == 1.0


@pytest.mark.parametrize(
    "span,status",
    [
        (CitationSpan(text="eGFR 30", start=4, end=11, source_id="p"), "exact"),
        (CitationSpan(text="eGFR 30", start=0, end=7, source_id="p"), "offset_mismatch"),
        (CitationSpan(text="eGFR 30", source_id="p"), "found_no_offsets"),
        (CitationSpan(text="eGFR 15", source_id="p"), "not_found"),
        (CitationSpan(text="eGFR 30", source_id="other"), "unverifiable"),
    ],
)
def test_citation_statuses(span, status):
    assert span_status(span, {"p": "Age eGFR 30 or more"}) == status
