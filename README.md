# DELTA Evidence Reader

**Read verification evidence repeatedly. Reconstruct it faithfully. Detect when it changes.**

DELTA Evidence Reader is a small, offline Python library for reading a defined, content-addressed certificate-evidence format. It reconstructs per-prefix records from shared evidence bodies, validates SHA-256 body digests and the representation manifest, and checks reconstruction against the supplied canonical records. A bounded LRU cache avoids reloading repeated bodies; an uncached reader is included as a reference and fallback.

**Release candidate:** `0.1.0-rc1` · **License:** MIT · **Runtime:** Python standard library · **Status:** pre-publication staging; not production-certified.

> **Scope:** This is an evidence *reader*, not a general SQL verifier, database engine, AI evaluator, or replacement for DELTA Verify v0.1.0. It validates evidence representation and reconstruction; it does not independently prove that the original transformation or its reference was semantically correct.

## Why it exists

Verification outputs can contain repeated material across many incremental states. Storing one body once is straightforward; reading it faithfully, handling corruption, and retaining an auditable path back to every record require a clear contract. This package provides that contract for two DELTA certificate representations.

| Capability | What is supported |
|---|---|
| Evidence reconstruction | `D_certificate` and `E_certificate_gzip` |
| Integrity | Body SHA-256, complete manifest checks before and after a read, final reconstruction audit |
| Repeated bodies | Bounded in-memory LRU of parsed immutable bodies |
| Safe fallback | Uncached reference reader, selected with `cache_enabled=False` |
| Failure behavior | Missing, malformed, changed or inconsistent evidence fails closed |
| Offline use | No external database, model API, or network requirement |

## Quick start

Requirements: Python 3.12 is the pinned test environment. Other recent Python 3 versions are not independently validated here. No third-party runtime package is needed.

Extract the release archive, then run from its root.

**Windows PowerShell**

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "src")
python -B -m unittest discover -s tests -p "test_*.py" -v
python examples\build_fixture.py
python examples\run_example.py
```

**macOS / Linux**

```bash
export PYTHONPATH="$PWD/src"
python3 -B -m unittest discover -s tests -p 'test_*.py' -v
python3 examples/build_fixture.py
python3 examples/run_example.py
```

The included synthetic example reconstructs **12 records**; in the verified local run it reported `integrity_pass: true`, `body_loads: 6`, and `cache_hits: 6`. Its records include several status values; the printed sample's `status` field is not a substitute for independently checking a whole transformation.

## Python interface

```python
from pathlib import Path
from delta_reader import EvidenceReader, ReaderConfig

reader = EvidenceReader(ReaderConfig(
    cache_enabled=True,
    cache_capacity=32,
    cache_max_bytes=1_048_576,
))

# `records` must be the canonical certificate records for the representation.
result = reader.read(records, "D_certificate", Path("examples/fixture"))
assert result.audit["integrity_pass"]
print(result.counters)
```

For an uncached read, set `cache_enabled=False`. Cache limits are measured by entry count and canonical serialized body bytes, **not by process RSS**. A large body can be validated and returned without being retained in the cache.

### How the reader works

```mermaid
flowchart LR
    A[Certificate records + representation root] --> B[Manifest validation]
    B --> C{Referenced body in cache?}
    C -- Yes --> D[Reuse immutable parsed body]
    C -- No --> E[Load, parse and verify SHA-256]
    E --> F[Bounded LRU, when eligible]
    F --> G[Reconstruct prefix record]
    D --> G
    G --> H[Manifest validation + final audit]
    H --> I[Records and audit, or integrity error]
```

The manifest check is not optional on cache hits. This is a conceptual diagram; `src/phase3_reader.py` defines the actual behavior.

## Integrity and trust boundaries

- The reader checks the representation files and supplied expected records; it does not establish that the expected records were authored independently or that their business policy is correct.
- The whole representation manifest is checked around a read to detect changes. This is a local integrity check, not a cryptographic signature or a defense against every malicious actor.
- The cache is instance-local and bounded by the configured count and body-byte budget. The default is 32 entries and 1 MiB of canonical body bytes.
- Tests cover corruption, malformed inputs, missing bodies, eviction, manifest invalidation, status preservation, and reconstruction. Passing tests do not establish universal soundness.

## Performance: the honest picture

The bounded LRU can substantially reduce repeated reads on **high-reuse** histories. It can also regress low- or moderate-reuse histories because caching and integrity bookkeeping add overhead. We therefore make **no general speedup or state-of-the-art claim**. The uncached path is retained for comparison and fallback.

Private Phase 4.1 benchmark measurements, including `PERFORMANCE_RESULTS.csv`, are deliberately **not** included in the release candidate. A future public performance claim should be backed by independently reproducible, cleared benchmark data.

## Project layout

```text
src/delta_reader.py       Public wrapper and configuration
src/phase3_reader.py      Bounded content-addressed LRU
src/phase2_original.py    Uncached reference reader
tests/                   Correctness and corruption tests
examples/                Deterministic synthetic fixture and runner
REPRODUCTION.md          Offline reproduction instructions
IMPLEMENTATION_AND_EVIDENCE_CONTRACT.md
LICENSE                  MIT
INTEGRITY_MANIFEST.csv    Content hashes
```

## Compatibility and project identity

DELTA Evidence Reader is a separate, first-party engineering release candidate. It is **not** DELTA Verify v0.1.0 and does not claim arbitrary SQL or financial semantics support. Only the two certificate formats listed above are supported.

## Citing, issues, and contribution

This package has not yet been publicly released or assigned a DOI. Do not invent a citation or archive URL. After an owner-authorized release, add the verified repository, version/tag, and citation metadata. For reproducibility, record the exact release archive hash and Python version.

**License:** MIT, subject to the included `LICENSE` and notices. **Author/copyright:** see `LICENSE`.
