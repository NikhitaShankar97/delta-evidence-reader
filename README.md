# DELTA Evidence Reader

**A small Python tool for checking and reading stored verification evidence.**

Imagine running the same data check after each update to a dataset. The results may refer to the same evidence over and over again. Keeping a separate copy for every step wastes space; repeatedly loading the same stored evidence wastes time.

DELTA Evidence Reader reads a specific format that stores shared evidence once and refers back to it from individual records. It checks the stored files for corruption, rebuilds the records, and checks them against the expected records supplied by the caller. When several records point to the same body, a bounded cache can avoid loading that body again.

It runs locally with Python's standard library. No database, cloud account, or model API is needed.

**Current version:** `0.1.0-rc1` (release candidate) · **License:** MIT · **Tested with:** Python 3.12

> **What this does not do:** It does not check whether a SQL query, financial calculation, or AI-generated transformation is correct. It checks whether evidence in the supported stored format can be read and reconstructed faithfully. Nor is it a substitute for a trusted digital signature or independently established reference data.

## Try it in a minute

You'll need Python 3.12 and a copy of this repository. Open a terminal in the repository's top-level folder.

**Windows PowerShell**

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "src")
python -B -m unittest discover -s tests -p "test_*.py" -v
python examples/build_fixture.py
python examples/run_example.py
```

**macOS or Linux**

```bash
export PYTHONPATH="$PWD/src"
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
python3 examples/build_fixture.py
python3 examples/run_example.py
```

The first command runs the tests. The second creates a small, entirely synthetic example. The third reads it twice: once with caching and once without, then compares the results.

A successful run reports **12 reconstructed records**, `integrity_pass: true`, and, for the included example, **6 body loads and 6 cache hits**. The `PASS` printed by the example means its reconstruction checks succeeded; it does *not* mean an underlying data transformation has been proven correct.

The fixture builder replaces only `examples/fixture/` in this checkout. Do not put your own data in that folder.

## What is being checked?

A few terms help explain the process:

| Term | Meaning here |
|---|---|
| **Evidence body** | The shared piece of recorded verification information that can be referenced by several records. |
| **Certificate** | A record pointing to an evidence body, along with its prefix, provenance, and other metadata. |
| **Prefix** | One step in an incremental history: the state after processing events up to that point. |
| **SHA-256 digest** | A fingerprint of file content used to detect unexpected changes. It is *not* a proof that the original content was correct. |
| **Manifest** | The list of expected representation files and their fingerprints. |
| **LRU cache** | A limited in-memory store that keeps recently used bodies, evicting older ones when full. |

The reader verifies the representation manifest before and after reading, checks referenced bodies, reconstructs records, and compares them with the supplied expected records. If a required file is missing, damaged, or inconsistent, it raises an error instead of silently treating the read as successful.

```mermaid
flowchart TD
    A[Certificates and stored evidence] --> B[Check file manifest]
    B --> C[Read body or reuse a cached copy]
    C --> D[Rebuild individual records]
    D --> E[Check manifest again and compare records]
    E --> F[Results and audit, or an error]
```

For precise details, see [the evidence contract](IMPLEMENTATION_AND_EVIDENCE_CONTRACT.md).

## Using it in Python

```python
import json
from pathlib import Path
from delta_reader import EvidenceReader, ReaderConfig

fixture = Path("examples/fixture")
expected = json.loads((fixture / "expected_records.json").read_text())

reader = EvidenceReader(ReaderConfig(cache_enabled=True))
result = reader.read(expected, "D_certificate", fixture)

print(len(result.records))               # 12
print(result.audit["integrity_pass"])   # True
print(result.counters["cache_hits"])    # 6 for the included fixture
```

Set `PYTHONPATH` as shown in the quick start before running that snippet. The `expected` records are supplied by the caller; the reader does not generate an independent correctness oracle.

To read without caching, use `ReaderConfig(cache_enabled=False)`. The defaults for caching are **32 entries** and **1 MiB of serialized body data**. These limits describe the cache, not the process's total RAM use.

## Supported formats and limitations

The current reader supports only the DELTA research formats `D_certificate` and `E_certificate_gzip`. It does not accept arbitrary JSON evidence, SQL queries, or database tables.

Caching helps most when many records reference the same body. It can make low- or moderate-reuse workloads slower because cache management has a cost. **We make no general speedup claim.** An uncached implementation remains included as a fallback.

The SHA-256 and manifest checks can detect changes relative to the supplied manifest. They cannot establish who created that manifest, whether the expected records are trustworthy, or whether the original computation followed the right business rules. The included tests demonstrate specific cases; they are not a security certification.

The original Phase 4.1 performance measurements are private and are not part of this repository.

## Files in this repository

| Location | What you'll find |
|---|---|
| `src/delta_reader.py` | The simple interface used in the example above. |
| `src/phase3_reader.py` | The bounded cache and evidence reader. |
| `src/phase2_original.py` | An uncached reader for comparison and fallback. |
| `examples/` | A synthetic fixture builder and example runner. |
| `tests/` | Correctness, corruption, and cache-behavior tests. |
| `REPRODUCTION.md` | Detailed local and offline-container instructions. |
| `IMPLEMENTATION_AND_EVIDENCE_CONTRACT.md` | File formats, checks, and failure behavior. |
| `INTEGRITY_MANIFEST.csv` | SHA-256 hashes for the repository files at the documented revision. |

## Project status

This is a public **release-candidate source repository**, not a formal tagged release or production-certified service. It is separate from [DELTA Verify](https://github.com/NikhitaShankar97/delta-verify), which has a different purpose and release history.

If you use it in a research result, record the exact Git commit, Python version, and any evidence fixtures used. There is no DOI for this reader release candidate.

Licensed under [MIT](LICENSE). Bugs or confusing documentation can be reported through GitHub Issues.
