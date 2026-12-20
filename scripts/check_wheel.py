"""Check an installed Concordyn the way a PyPI user gets it. Run in a clean environment, from a
folder outside the repository, after `pip install dist/concordyn-*.whl`:

    python path/to/check_wheel.py

Fails unless: the four packs are found inside the installed package (not in a checkout), every
pack matches its checksums, and every run's report is byte-for-byte the committed golden report.
"""

from __future__ import annotations

import sys
from pathlib import Path

import concordyn
from concordyn.engine.evaluate import report_to_json
from concordyn.packs import FilesystemLoader, verify_pack
from concordyn.packs.loader import bundled_root, default_root

PACKS = {"eligibility-screening-synthetic-v1", "eligibility-screening-t2d-synthetic-v1",
         "eligibility-trajectory-synthetic-v1", "protoscreen-agent-recorded-v1"}


def main() -> int:
    root = bundled_root()
    if root is None or "site-packages" not in root.parts or root != default_root():
        print(f"FAIL: packs not found inside the installed package (bundled_root={root})")
        return 1
    loader = FilesystemLoader()
    found = {m.pack_id for m in loader.list_packs()}
    if found != PACKS:
        print(f"FAIL: packs found {sorted(found)}")
        return 1
    for pack_id in sorted(found):
        pack = loader.load(pack_id)
        res = verify_pack(pack.path)
        if not res.ok:
            print(f"FAIL: {pack_id} checksums: {res}")
            return 1
        for run_id in pack.metadata.runs:
            expected = (pack.path / "expected" / f"{run_id}.report.json").read_bytes().replace(b"\r\n", b"\n")
            if report_to_json(pack.evaluate(run_id)).encode("utf-8") != expected:
                print(f"FAIL: {pack_id}/{run_id} report differs from the golden report")
                return 1
            print(f"ok  {pack_id}/{run_id}")
    print(f"Concordyn {concordyn.__version__} from {Path(concordyn.__file__).parent}: all packs verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
