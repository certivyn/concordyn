"""Bad input is rejected with every problem listed, a field path and a hint."""

import pytest

from concordyn import evaluate
from concordyn.engine.validation import ConcordynInputError, validate_records
from tests.conftest import rec


def _fields(result):
    return {(e.record_index, e.field, e.error_type) for e in result.errors}


def test_schema_errors_have_paths_and_hints():
    bad = [
        {"gold": {"label": "yes"}, "final_output": {"label": "yes"}},                      # no record_id
        {"record_id": "b", "gold": {"label": "yes"}, "final_output": {"label": "yes", "p_positive": 1.5}},
        {"record_id": "c", "gold": {"label": "yes"}, "final_output": {"label": "no"}, "prediction": "x"},
        {"record_id": "d", "citation_spans": [{"text": "q", "start": 5}]},
    ]
    res = validate_records(bad, {"positive_label": "yes"})
    assert not res.valid
    f = _fields(res)
    assert (0, "record_id", "missing") in f
    assert (1, "final_output.p_positive", "less_than_equal") in f
    assert (2, "prediction", "extra_forbidden") in f
    assert any(e.record_index == 3 and e.field.startswith("citation_spans.0") for e in res.errors)
    assert all(e.hint for e in res.errors)


def test_cross_record_errors():
    res = validate_records([rec("a", "yes", "yes"), rec("a", "no", "maybe")], {})
    types = {e.error_type for e in res.errors}
    assert {"duplicate", "missing", "too_many_labels"} <= types  # missing = positive_label


def test_evaluate_raises_with_full_list():
    with pytest.raises(ConcordynInputError) as info:
        evaluate([{"record_id": "a"}, {"record_id": "a"}], {"positive_label": "yes"})
    assert info.value.result.errors
    assert "first:" in str(info.value)


def test_nothing_to_score():
    with pytest.raises(ConcordynInputError):
        evaluate([{"record_id": "a", "gold": {"label": "yes"}}], {"positive_label": "yes"})


def test_labels_from_csv_numbers_are_accepted():
    res = validate_records([{"record_id": "a", "gold": {"label": 1}, "final_output": {"label": 0},
                             "subgroup_fields": {"site": 3}}], {"positive_label": "1"})
    assert res.valid


def test_trajectory_steps_are_stored_not_scored():
    r = rec("a", "yes", "yes")
    r["trajectory"] = [{"step_id": "s1", "action_type": "tool_call", "tool_name": "screen_patient"}]
    rep = evaluate([r], {"positive_label": "yes", "calibration_bootstrap": 0})
    assert rep.trajectory.n_steps == 1 and rep.trajectory.scored is False
    assert any(w.code == "trajectory_not_scored" for w in rep.warnings)
