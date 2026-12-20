"""Concordyn: measure how closely clinical AI agents agree with reference answers.

Concordyn reports agreement with the gold labels you supply. It does not
establish clinical ground truth.
"""

__version__ = "2.0.0a3"
SCHEMA_VERSION = "1.1"

from concordyn.engine.checks import check_runs  # noqa: E402
from concordyn.engine.evaluate import evaluate  # noqa: E402
from concordyn.schemas.checks import CheckSettings, RunCheckInput, RunCheckReport  # noqa: E402
from concordyn.schemas.config import EvalConfig  # noqa: E402
from concordyn.schemas.records import (  # noqa: E402
    CitationSpan,
    EvalRecord,
    GoldLabel,
    Prediction,
    TrajectoryStep,
)

__all__ = [
    "__version__",
    "SCHEMA_VERSION",
    "evaluate",
    "check_runs",
    "RunCheckInput",
    "CheckSettings",
    "RunCheckReport",
    "EvalConfig",
    "EvalRecord",
    "Prediction",
    "GoldLabel",
    "CitationSpan",
    "TrajectoryStep",
]
