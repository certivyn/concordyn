"""Write the published JSON Schemas to docs/schemas/.

    python scripts/export_schemas.py

tests/test_schema_freeze.py fails if the code's schemas drift from these
files. Changing a released schema is a deliberate act: bump SCHEMA_VERSION,
re-run this script, and say what changed in the release notes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from concordyn import SCHEMA_VERSION  # noqa: E402
from concordyn.schemas import (  # noqa: E402
    CheckSettings,
    EvalConfig,
    EvalRecord,
    EvaluationReport,
    RunCheckInput,
    RunCheckReport,
)

MODELS = {
    "eval_record": EvalRecord,
    "eval_config": EvalConfig,
    "evaluation_report": EvaluationReport,
    "run_check_input": RunCheckInput,
    "check_settings": CheckSettings,
    "run_check_report": RunCheckReport,
}


def schema_text(model) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    out = ROOT / "docs" / "schemas" / f"v{SCHEMA_VERSION}"
    out.mkdir(parents=True, exist_ok=True)
    for name, model in MODELS.items():
        (out / f"{name}.schema.json").write_bytes(schema_text(model).encode("utf-8"))
    print(f"Wrote {len(MODELS)} schemas to {out}")


if __name__ == "__main__":
    main()
