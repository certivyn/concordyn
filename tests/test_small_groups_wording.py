"""A group too small to compare says so, with the count and the minimum: "not compared" reads like "no problem"."""

from concordyn import evaluate
from concordyn.reporting.markdown import to_markdown


def _records(n_small: int) -> list[dict]:
    rows = [("no", "eligible", "eligible")] * 40 + [("no", "ineligible", "ineligible")] * 40
    rows += [("yes", "eligible", "ineligible")] * n_small + [("yes", "ineligible", "ineligible")] * 40
    return [{"record_id": f"SYN-{i}", "gold": {"label": gold}, "final_output": {"label": said}, "subgroup_fields": {"obesity": group}}
            for i, (group, gold, said) in enumerate(rows)]


def _row(n_small: int) -> str:
    report = evaluate(_records(n_small), {"task_type": "binary", "positive_label": "eligible", "subgroup_columns": ["obesity"]})
    text = to_markdown(report)
    assert "marked *too few to compare*: nothing is known about their gap" in text
    return next(line for line in text.splitlines() if line.startswith("| yes |"))


def test_a_small_group_shows_its_count_and_the_minimum():
    assert "(6/6; CI 0.610–1.000) *too few to compare: 6, needs 30* |" in _row(6)
    assert "*too few to compare: 0, needs 30*" in _row(0)
    assert "*too few to compare: 29, needs 30*" in _row(29)


def test_a_group_at_the_minimum_is_compared():
    assert "too few" not in _row(30)
