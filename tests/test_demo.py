"""The public demo (demo/app.py): its numbers, and every page and choice running without an error.

The logic tests need nothing extra. The page tests need Streamlit and are skipped without it; CI runs
them in the "demo" job.
"""

import json
import socket

import pytest

from concordyn import check_runs
from concordyn.packs import FilesystemLoader
from concordyn.schemas.checks import ISSUE_CODES
from demo.logic import ISSUE_TEXT, PLANTED_PACKS, as_live_runs, clear_gaps, headline_rows, planted_rows
from tests.conftest import ROOT

APP = str(ROOT / "demo" / "app.py")


@pytest.fixture(scope="module")
def loader():
    return FilesystemLoader([ROOT / "benchmarks"])


@pytest.mark.parametrize("pack_id", PLANTED_PACKS)
def test_every_planted_fault_is_shown_as_found(loader, pack_id):
    pack = loader.load(pack_id)
    expected = json.loads((pack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))
    rows = planted_rows(pack_id, expected, pack.evaluate("planted_faults").model_dump(mode="json"))
    assert len(rows) >= 7
    assert [r for r in rows if r["Match"] != "✅"] == []


def test_a_wrong_count_shows_as_not_found(loader):
    pack_id = "eligibility-screening-synthetic-v1"
    pack = loader.load(pack_id)
    expected = json.loads((pack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))
    expected["expected"]["silent_failures"]["n"] += 1
    rows = planted_rows(pack_id, expected, pack.evaluate("planted_faults").model_dump(mode="json"))
    assert [r["What was planted"] for r in rows if r["Match"] == "❌"] == [
        "Confident wrong 'eligible' answers (silent failures)"]


def test_headline_and_gaps_on_the_t2d_template(loader):
    report = loader.load("eligibility-screening-t2d-synthetic-v1").evaluate("template").model_dump(mode="json")
    rows = {r["Measure"]: r["Value"] for r in headline_rows(report)}
    assert rows["False-negative rate"].startswith("0.562  (145/258)")
    assert rows["Accuracy"].startswith("0.957")
    top = clear_gaps(report)[0]
    assert (top["Column"], top["Metric"], top["Worse group"]) == ("obesity flag", "False-negative rate", "yes")


def test_every_issue_code_is_explained():
    assert set(ISSUE_TEXT) == set(ISSUE_CODES)


def test_metric_names_match_the_plot_labels():
    from concordyn.reporting.plots import METRIC_LABELS
    from demo.logic import METRIC_NAMES
    assert METRIC_NAMES == METRIC_LABELS


def test_live_runs_match_the_tested_conversion(loader):
    pack = loader.load("eligibility-trajectory-synthetic-v1")
    report = check_runs(as_live_runs(pack.records("clean")), sources=pack.sources())
    assert report.n_runs == report.n_runs_without_issues == 500


# ------------------------------------------------------------------ pages (need Streamlit)


LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_real_connect = socket.socket.connect


def _no_outside_network(sock, address, *args, **kwargs):
    """Allow connections inside this computer only. Python's own event loop on Windows connects to
    127.0.0.1 to wake itself up; anything else means the demo is reaching the network."""
    host = address[0] if isinstance(address, tuple) else address
    if host in LOOPBACK:
        return _real_connect(sock, address, *args, **kwargs)
    raise AssertionError(f"the demo must not open network connections (tried {address!r})")


def test_network_guard_allows_loopback_and_blocks_the_rest(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _no_outside_network)
    # What Python's event loop does on Windows: connect to a listening socket on 127.0.0.1.
    with socket.socket() as server, socket.socket() as client:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        client.connect(server.getsockname())
    with socket.socket() as s, pytest.raises(AssertionError, match="network"):
        s.connect(("192.0.2.1", 443))


@pytest.fixture
def app(monkeypatch):
    testing = pytest.importorskip("streamlit.testing.v1")
    monkeypatch.setattr(socket.socket, "connect", _no_outside_network)
    at = testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception
    return at


def _go(at, page):
    at.sidebar.radio(key="page").set_value(page).run()
    assert not at.exception, at.exception


def test_start_page_shows_the_notice(app):
    assert "synthetic" in app.info[0].value
    assert "no API key" in app.info[0].value


def test_score_page_every_pack_and_run(app, loader):
    _go(app, "Score a run")
    for m in loader.list_packs():
        app.selectbox(key="score_pack").set_value(m.pack_id).run()
        for run_id in m.runs:
            app.selectbox(key="score_run").set_value(run_id).run()
            assert not app.exception, (m.pack_id, run_id, app.exception)
            for i in range(len(app.selectbox(key="score_metric").options)):
                app.selectbox(key="score_metric").select_index(i).run()
                assert not app.exception, (m.pack_id, run_id, i)


def test_planted_page_finds_everything(app):
    _go(app, "Were the planted faults found?")
    for pack_id in PLANTED_PACKS:
        app.selectbox(key="planted_pack").set_value(pack_id).run()
        assert not app.exception
        found = app.metric[0].value
        n = found.split(" of ")[1]
        assert found == f"{n} of {n}", (pack_id, found)


def test_check_page_every_set_and_filter(app):
    _go(app, "Check one agent run")
    for i in range(len(app.selectbox(key="check_set").options)):
        app.selectbox(key="check_set").select_index(i).run()
        for j in range(len(app.selectbox(key="check_filter").options)):
            app.selectbox(key="check_filter").select_index(j).run()
            assert not app.exception, (i, j, app.exception)
    app.selectbox(key="check_set").set_value(
        "eligibility-trajectory-synthetic-v1|planted_faults").run()
    app.selectbox(key="check_filter").set_value("missing_check").run()
    text = " ".join(m.value for m in app.markdown)
    assert "missing_check" in text and "screen_patient" in text


def test_recorded_page(app):
    _go(app, "Real agent runs")
    values = [m.value for m in app.metric]
    assert values == ["150 of 150", "150 of 150", "0 of 150"]
