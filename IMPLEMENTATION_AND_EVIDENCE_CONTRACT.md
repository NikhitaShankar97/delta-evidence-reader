# How the evidence reader works

This document describes what the reader can check. Start with the [README](README.md) if you are new to the project.

## The stored representation

The reader supports two certificate formats created by the DELTA research prototype:

- `D_certificate`: certificate and index files (`certificates.jsonl`, `certificates.index.jsonl`) and JSON bodies in `bodies/`.
- `E_certificate_gzip`: the corresponding gzip-compressed representation.

Each certificate identifies a prefix (a step in an incremental history), points to a body, and carries metadata including coverage, input identity, provenance, and hashes. The bodies contain recorded outcomes and candidate/reference values, including first-divergence information where present.

The reader preserves status values such as `PASS`, `FAIL`, `INCOMPLETE`, and `ERROR`. It does not decide whether the original program was correct.

## Reading safely

`src/delta_reader.py` exposes the public `EvidenceReader` API. The bounded LRU reader is implemented in `src/phase3_reader.py`; the uncached fallback lives in `src/phase2_original.py`.

The reader checks the representation manifest before reading and again afterward. It validates stored bodies, reconstructs the required records, and compares the result with the expected records provided by the caller. A missing body, malformed record, hash mismatch, changed manifest, count mismatch, or failed reconstruction audit raises `CacheIntegrityError`.

Repeated bodies can be held in an immutable parsed form in the cache. The cache has limits on entries and serialized body bytes. A body too large to retain can still be loaded and checked for the current read. A cache hit does not bypass the surrounding manifest checks.

## Where the guarantee ends

These checks establish consistency with the supplied files, expected records, and integrity manifest under the tested contract. They do not prove that the expected records were generated independently, that the business rules were correct, or that the manifest was signed by a trusted party.

This package is not a database engine, generalized SQL verifier, incremental computation framework, or security sandbox. The tests cover specific failure and reconstruction cases rather than every possible attack or corruption pattern.
