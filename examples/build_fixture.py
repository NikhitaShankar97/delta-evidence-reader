"""Build the small deterministic D-certificate example shipped with rc1."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import phase2_original as phase2  # noqa: E402


def main() -> int:
    fixture = Path(__file__).resolve().parent / "fixture"
    # Rebuild only the shipped synthetic fixture so the documented command is
    # repeatable after a prior run.  This does not touch any user-selected
    # evidence directory.
    if fixture.exists():
        shutil.rmtree(fixture)
    fixture.mkdir(parents=True, exist_ok=True)
    records = phase2.make_case(12, 29, "high_reuse")
    phase2.write_representation(records, "D_certificate", fixture)
    (fixture / "expected_records.json").write_text(
        phase2.canonical(records) + "\n", encoding="utf-8"
    )
    print(json.dumps({"fixture": str(fixture), "records": len(records), "arm": "D_certificate"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
