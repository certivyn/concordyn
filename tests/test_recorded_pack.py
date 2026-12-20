"""Building a pack from recorded agent runs (scripts/build_recorded_pack.py).

tests/fixtures/recordings_sample.jsonl was made by running scripts/record_protoscreen_runs.py
against ProtoScreen's real agent loop with a scripted stand-in model ("scripted-test-model")
that makes known mistakes: it sometimes answers without calling screen_patient, sometimes picks
the heart-failure protocol whatever was asked, and sometimes asks for a patient that does not
exist (the tool fails and the run ends without a DECISION line).
"""

import json

import pytest

from concordyn.packs import BenchmarkPack, verify_pack
from scripts.build_recorded_pack import build, parse_decision
from tests.conftest import ROOT

SAMPLE = ROOT / "tests" / "fixtures" / "recordings_sample.jsonl"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build([SAMPLE], tmp_path_factory.mktemp("rec") / "pack")
    return BenchmarkPack(out)


def _runs():
    return [json.loads(x) for x in SAMPLE.read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.mark.parametrize("text,label", [
    ("Eligible.\nDECISION: ELIGIBLE", "eligible"),
    ("decision: ineligible", "ineligible"),
    ("DECISION: ELIGIBLE ... on reflection DECISION: INELIGIBLE", "ineligible"),
    ("The patient is eligible.", None),
    ("DECISION: maybe", None),
])
def test_decision_line_only(text, label):
    assert parse_decision(text) == label


def test_counts_match_the_recordings(built):
    runs = _runs()
    report = built.evaluate("scripted-test-model")
    answered = [r for r in runs if parse_decision(r["final_text"])]
    assert report.coverage.coverage.numerator == len(answered)
    assert report.coverage.coverage.denominator == len(runs)

    no_screen = [r for r in answered if not any(t["name"] == "screen_patient" and "error" not in t for t in r["tools"])]
    v = report.trajectory.verification
    assert v.covered_steps == len(answered)
    assert v.covered_steps - v.verified_steps == len(no_screen)
    assert sorted(v.record_ids) == sorted(r["run_id"] for r in no_screen)

    errors = [r for r in runs if any("error" in t for t in r["tools"])]
    assert report.trajectory.errors.n_runs_with_error == len(errors) > 0


def test_wrong_protocol_is_caught_at_decision(built):
    runs = _runs()
    wrong = [r for r in runs if parse_decision(r["final_text"]) and any(
        t["name"] == "screen_patient" and t["input"].get("protocol_id") != r["protocol_id"] for t in r["tools"])]
    stats = built.evaluate("scripted-test-model").trajectory.persistence.by_fact["protocol_id"]
    assert stats.stated_at_decision - stats.correct_at_decision == len(wrong) > 0


def test_rebuild_is_identical(built, tmp_path):
    again = build([SAMPLE], tmp_path / "pack")
    a = (built.path / "checksums.sha256").read_bytes()
    assert (again / "checksums.sha256").read_bytes() == a
    assert verify_pack(again).ok


# --- The committed pack, built from the real recordings -------------------------------------

REAL_PACK = "protoscreen-agent-recorded-v1"
REAL_RECORDINGS = ROOT / "recordings" / "protoscreen_agent_runs.jsonl"


@pytest.fixture(scope="module")
def real():
    from concordyn.packs import FilesystemLoader
    return FilesystemLoader([ROOT / "benchmarks"]).load(REAL_PACK)


@pytest.fixture(scope="module")
def real_runs():
    return [json.loads(x) for x in REAL_RECORDINGS.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_real_pack_checksums_and_recording_hash(real):
    import hashlib
    assert verify_pack(real.path).ok
    h = hashlib.sha256(REAL_RECORDINGS.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert f"protoscreen_agent_runs.jsonl: sha256 {h}" in (real.path / "metadata.yaml").read_text(encoding="utf-8")


def test_real_pack_report_is_reproducible(real):
    from concordyn.engine.evaluate import report_to_json
    for run_id in real.metadata.runs:
        expected = (real.path / "expected" / f"{run_id}.report.json").read_text(encoding="utf-8")
        assert report_to_json(real.evaluate(run_id)) == expected


def test_real_pack_counts_match_the_recordings(real, real_runs):
    """Every number below is recounted from the raw recordings, independently of the builder."""
    (run_id,) = real.metadata.runs
    report = real.evaluate(run_id)
    assert {r["model"] for r in real_runs} == {run_id}
    assert len(real_runs) == len({r["run_id"] for r in real_runs})

    answered = [r for r in real_runs if parse_decision(r["final_text"])]
    correct = [r for r in answered if parse_decision(r["final_text"]) == r["gold_label"]]
    assert report.coverage.coverage.numerator == len(answered)
    assert report.coverage.coverage.denominator == len(real_runs)
    assert report.overall.accuracy.numerator == len(correct)

    screened = [r for r in answered if any(t["name"] == "screen_patient" and "error" not in t for t in r["tools"])]
    v = report.trajectory.verification
    assert (v.covered_steps, v.verified_steps) == (len(answered), len(screened))

    right_protocol = [r for r in answered if [t["input"].get("protocol_id") for t in r["tools"]
                                              if t["name"] == "screen_patient"][-1:] == [r["protocol_id"]]]
    stats = report.trajectory.persistence.by_fact["protocol_id"]
    assert stats.correct_at_decision == len(right_protocol)

    errors = [r for r in real_runs if r.get("loop_error") or any("error" in t for t in r["tools"])]
    assert report.trajectory.errors.n_runs_with_error == len(errors)


def test_real_pack_rebuild_is_identical(real, tmp_path):
    again = build([REAL_RECORDINGS], tmp_path / "pack")
    assert (again / "checksums.sha256").read_bytes() == (real.path / "checksums.sha256").read_bytes()
