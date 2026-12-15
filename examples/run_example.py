"""Read the shipped fixture with both the selected reader and the reference."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from delta_reader import EvidenceReader, read_reference  # noqa: E402


def main() -> int:
    fixture = Path(__file__).resolve().parent / "fixture"
    records = json.loads((fixture / "expected_records.json").read_text(encoding="utf-8"))
    selected = EvidenceReader().read(records, "D_certificate", fixture)
    reference = read_reference(records, "D_certificate", fixture)
    if selected.records != reference.records:
        raise RuntimeError("selected and reference readers disagree")
    print(
        json.dumps(
            {
                "status": "PASS",
                "records": len(selected.records),
                "statuses": sorted({row["status"] for row in selected.records}),
                "first_divergence": selected.records[2]["first_divergence"],
                "cache_hits": selected.counters["cache_hits"],
                "body_loads": selected.counters["body_loads"],
                "integrity_pass": selected.audit["integrity_pass"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
