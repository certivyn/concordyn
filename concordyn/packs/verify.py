"""Pack checksums: prove a pack on this machine is byte-for-byte the published one.

Hashes are taken after turning Windows line endings into "\\n", so a pack
checked out on Windows verifies the same as on Linux or macOS.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict

CHECKSUM_FILE = "checksums.sha256"


class VerifyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    n_files: int
    mismatched: list[str]
    missing: list[str]
    unlisted: list[str]


def file_hash(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _pack_files(pack: Path) -> list[str]:
    return sorted(
        p.relative_to(pack).as_posix()
        for p in pack.rglob("*")
        if p.is_file() and p.name != CHECKSUM_FILE and "__pycache__" not in p.parts
    )


def write_checksums(pack: Path) -> Path:
    lines = [f"{file_hash(pack / rel)}  {rel}" for rel in _pack_files(pack)]
    out = pack / CHECKSUM_FILE
    out.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return out


def verify_pack(pack: Path) -> VerifyResult:
    pack = Path(pack)
    listed: dict[str, str] = {}
    for line in (pack / CHECKSUM_FILE).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n"):
        if line.strip():
            digest, rel = line.split("  ", 1)
            listed[rel] = digest
    mismatched, missing = [], []
    for rel, digest in sorted(listed.items()):
        p = pack / rel
        if not p.exists():
            missing.append(rel)
        elif file_hash(p) != digest:
            mismatched.append(rel)
    unlisted = [rel for rel in _pack_files(pack) if rel not in listed]
    return VerifyResult(
        ok=not (mismatched or missing or unlisted),
        n_files=len(listed),
        mismatched=mismatched,
        missing=missing,
        unlisted=unlisted,
    )
