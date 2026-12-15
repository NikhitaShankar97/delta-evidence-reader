# Implementation and evidence contract

`src/delta_reader.py` exposes the selected bounded reader. Its cache logic is
implemented in `src/phase3_reader.py`; the uncached reference implementation
is `src/phase2_original.py` and is used by `read_reference` and disabled-cache
mode.

Supported inputs are the Phase 2 certificate representations:

* `D_certificate`: `certificates.jsonl`, `certificates.index.jsonl`, and JSON
  bodies under `bodies/`.
* `E_certificate_gzip`: the corresponding gzip-compressed representation.

Certificates carry schema version, prefix, coverage, input identity,
provenance, integrity hash, reuse claim, and body hash. Bodies carry status,
candidate/reference values, outcome precedence, and first-divergence fields.
The reader preserves `PASS`, `FAIL`, `INCOMPLETE`, and `ERROR` values.

On every read, the complete file manifest is checked before and after body
access. A changed manifest, missing body, malformed stream, digest mismatch,
certificate-count mismatch, or failed reconstruction audit raises
`CacheIntegrityError` instead of serving stale evidence. Cached mappings and
nested lists are immutable private objects. The cache is bounded by entry count
and canonical body bytes; an over-large body is checked and used for that read
but is not retained.

This contract covers deterministic evidence reconstruction, not database query
semantics, dependency-aware invalidation, incremental computation, or a
production storage service. The packaged tests demonstrate covered behavior,
not universal soundness.
