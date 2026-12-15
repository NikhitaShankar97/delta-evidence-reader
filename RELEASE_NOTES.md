# DELTA Evidence Reader 0.1.0-rc1 — Proposed release notes

**Release candidate v0.1.0-rc1.**

This initial release candidate packages a bounded, content-addressed LRU reader for the DELTA `D_certificate` and `E_certificate_gzip` evidence formats. It also includes an uncached reference reader, synthetic fixture, integrity tests, and offline reproduction instructions.

### Included

- Read and reconstruct certificate evidence with validated SHA-256 body digests.
- Validate the complete representation manifest before and after reads.
- Use a bounded cache of immutable parsed bodies when content repeats.
- Detect missing/corrupt/changed evidence and fail closed.
- Compare behavior with an uncached reference path.
- Run without third-party Python runtime dependencies or external services.

### Verification

The isolated offline release candidate tests passed **16/16**. The included 12-record synthetic example reconstructed successfully with integrity validation. These are engineering tests, not a proof of arbitrary transformation correctness.

### Limits and performance

Cache benefit is workload-dependent; some low- and moderate-reuse conditions regress. No universal speedup claim. This is not DELTA Verify v0.1.0, a general SQL verifier, or a production-certified service. Private Phase 4.1 benchmark data is excluded.

### Before publication

Verify the owner-approved target repository, tag, release description, package hash, license, and provenance. Publication requires separate explicit authorization.
