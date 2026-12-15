# Dependency and license audit

## Runtime and test dependencies

The reader and its packaged tests use Python standard-library modules only,
including `dataclasses`, `gzip`, `hashlib`, `json`, `pathlib`, `tempfile`, and
`unittest`. No third-party runtime or test package is bundled or required.
There is no network, database account, model API, or cloud-service dependency.

The pinned Docker image used for validation is external infrastructure and is
not included in the package. The complete image digest and resource boundary
are documented in `REPRODUCTION.md` and the staging audit.

## Source boundary

The package contains the owner-cleared Phase 2 reference reader, the owner-
cleared Phase 3 bounded LRU reader, the release wrapper, tests, a generated
synthetic fixture, and release documentation. No adaptive-reader source,
private Phase 4.1 measurement, benchmark result, credential, or vendored
third-party code is included.

The optional `zstandard` availability probe in the retained historical reader
CLI is not a required path for the packaged reader, tests, or example; no
`zstandard` package is bundled or installed by this distribution.

## Redistribution

The owner provided authorization for this package's first-party material and
MIT licensing scope. `LICENSE` and `NOTICE.md` state the package boundary.
This authorization does not transfer rights to other DELTA Verify, DELTA
ProofLab, DELTA AgentLab, MINERVA, benchmark, or private research artifacts.
