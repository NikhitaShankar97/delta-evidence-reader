"""Public release-facing API for bounded content-addressed evidence reading.

This module exposes the selected Phase 3 implementation without changing its
integrity contract.  It is a small standard-library wrapper around the frozen
Phase 3 reader and the frozen Phase 2 reference reader.  No network access or
global cache is used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import phase2_original as reference
from phase3_reader import CacheIntegrityError, ParsedBodyLRU, read_certificate_cached


RELEASE_VERSION = "0.1.0-rc1"
SUPPORTED_ARMS = ("D_certificate", "E_certificate_gzip")


@dataclass(frozen=True)
class ReaderConfig:
    """Explicit cache settings for one reader instance.

    ``cache_enabled=False`` selects the uncached reference path.  The cache is
    bounded independently by entry count and canonical body bytes.
    """

    cache_enabled: bool = True
    cache_capacity: int = 32
    cache_max_bytes: int = 1_048_576

    def validate(self) -> None:
        if self.cache_capacity < 1:
            raise ValueError("cache_capacity must be positive")
        if self.cache_max_bytes < 1:
            raise ValueError("cache_max_bytes must be positive")


@dataclass(frozen=True)
class ReadResult:
    """Reconstructed evidence and audit data for one complete read."""

    records: list[dict[str, Any]]
    audit: dict[str, Any]
    counters: dict[str, Any]


def _audit_or_raise(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> dict[str, Any]:
    audit = reference.audit(expected, actual)
    if not audit["integrity_pass"]:
        details = "; ".join(audit["integrity_failures"])
        raise CacheIntegrityError(f"reconstructed evidence failed integrity audit: {details}")
    return audit


def read_reference(records: list[dict[str, Any]], arm: str, root: Path) -> ReadResult:
    """Read using the original uncached Phase 2 implementation and audit it."""

    reconstructed, timing = reference.read_representation(records, arm, root)
    audit = _audit_or_raise(records, reconstructed)
    counters: dict[str, Any] = {
        "cache_enabled": False,
        "body_loads": None,
        "cache_hits": 0,
        "evictions": 0,
        **timing,
    }
    return ReadResult(reconstructed, audit, counters)


class EvidenceReader:
    """Read D/E certificate evidence with an explicit bounded cache policy."""

    def __init__(self, config: ReaderConfig | None = None) -> None:
        self.config = config or ReaderConfig()
        self.config.validate()
        self._cache = (
            ParsedBodyLRU(self.config.cache_capacity, self.config.cache_max_bytes)
            if self.config.cache_enabled
            else None
        )

    @property
    def cache(self) -> ParsedBodyLRU | None:
        """Return this instance's cache, or ``None`` when caching is disabled."""

        return self._cache

    def clear_cache(self) -> None:
        """Discard cached bodies and retain the explicit reader configuration."""

        if self._cache is not None:
            self._cache.clear()

    def read(self, records: list[dict[str, Any]], arm: str, root: Path) -> ReadResult:
        """Reconstruct and integrity-audit one complete certificate stream.

        The reader accepts only the two certificate representations supported by
        the selected LRU implementation.  Missing bodies, malformed JSON,
        digest mismatches, manifest changes, count mismatches, and any mismatch
        in required-prefix evidence raise :class:`CacheIntegrityError`.
        """

        if arm not in SUPPORTED_ARMS:
            raise ValueError(f"selected reader supports only {SUPPORTED_ARMS}: {arm}")
        if self._cache is None:
            return read_reference(records, arm, root)
        reconstructed, counters = read_certificate_cached(records, arm, root, self._cache)
        audit = _audit_or_raise(records, reconstructed)
        counters = {
            "cache_enabled": True,
            **counters,
            "cache_resident_bytes": self._cache.resident_bytes,
        }
        return ReadResult(reconstructed, audit, counters)


def read(
    records: list[dict[str, Any]],
    arm: str,
    root: Path,
    *,
    cache_enabled: bool = True,
    cache_capacity: int = 32,
    cache_max_bytes: int = 1_048_576,
) -> ReadResult:
    """Convenience function using a fresh explicitly configured reader."""

    return EvidenceReader(
        ReaderConfig(
            cache_enabled=cache_enabled,
            cache_capacity=cache_capacity,
            cache_max_bytes=cache_max_bytes,
        )
    ).read(records, arm, root)
