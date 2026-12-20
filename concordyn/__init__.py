"""Concordyn: measure how closely clinical AI agents agree with reference answers.

Concordyn reports agreement with the gold labels you supply. It does not
establish clinical ground truth.
"""

__version__ = "1.0.0"
SCHEMA_VERSION = "1.0"

from concordyn.engine.evaluate import evaluate  # noqa: E402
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
    "EvalConfig",
    "EvalRecord",
    "Prediction",
    "GoldLabel",
    "CitationSpan",
    "TrajectoryStep",
]
