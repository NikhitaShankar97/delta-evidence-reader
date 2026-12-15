# DELTA Evidence Reader 0.1.0-rc1 — release-candidate notes

This is the first public source release candidate for DELTA Evidence Reader, a small offline Python tool for reading and checking stored verification evidence.

It reconstructs records from shared evidence bodies, validates content hashes and manifests, and includes a bounded LRU cache that avoids repeated body loads when there is enough reuse. The uncached reader is also included.

The repository includes a synthetic 12-record example, 16 packaged correctness tests, and instructions for running them locally. The original offline release-candidate test run passed all 16 tests. GitHub Actions also tests subsequent pushes.

**Limits:** The tool supports only `D_certificate` and `E_certificate_gzip`. It does not verify arbitrary SQL or prove the correctness of a transformation. Caching is not always faster; low- and moderate-reuse workloads can regress. No general performance advantage is claimed.

Private Phase 4.1 measurements and adaptive-reader experiments are not included. The source repository is public, but no formal tagged prerelease or DOI has been created yet.
