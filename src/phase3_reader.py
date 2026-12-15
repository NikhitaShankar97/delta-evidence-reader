"""Bounded, integrity-preserving body cache for the Phase 2 certificate reader.

This module is intentionally an isolated engineering change.  It imports the
copied frozen implementation as ``phase2_original`` and does not modify it.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import gzip
import json
import time

import phase2_original as phase2


class CacheIntegrityError(RuntimeError):
    """Raised when evidence or its manifest cannot be trusted."""


class FrozenDict(dict):
    """JSON-compatible read-only dict used only inside the private cache."""

    def _immutable(self, *args: Any, **kwargs: Any) -> None:
        raise TypeError("cached evidence bodies are immutable")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = _immutable

    def __ior__(self, other: Any) -> "FrozenDict":
        self._immutable(other)
        return self


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return FrozenDict({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class CacheCounters:
    body_loads: int = 0
    parse_operations: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    evictions: int = 0
    manifest_checks: int = 0


class ParsedBodyLRU:
    """A bounded cache whose entries are private immutable body mappings.

    A cache residency is bound to one representation root, arm, and complete
    SHA-256 file manifest.  The manifest is checked before and after each full
    read.  Thus a changed, missing, or corrupted file cannot be silently
    satisfied by a prior cache entry.
    """

    def __init__(self, capacity: int = 32, max_bytes: int = 1_048_576) -> None:
        if capacity < 1:
            raise ValueError("cache capacity must be positive")
        if max_bytes < 1:
            raise ValueError("cache max_bytes must be positive")
        self.capacity = capacity
        self.max_bytes = max_bytes
        self._entries: OrderedDict[tuple[str, bool], tuple[Any, int]] = OrderedDict()
        self._resident_bytes = 0
        self._root: Path | None = None
        self._arm: str | None = None
        self._manifest: str | None = None
        self._counters = CacheCounters()

    def _replace_counters(self, **updates: int) -> None:
        values = self._counters.__dict__.copy()
        values.update(updates)
        self._counters = CacheCounters(**values)

    def counters(self) -> CacheCounters:
        return self._counters

    def clear(self) -> None:
        self._entries.clear()
        self._resident_bytes = 0

    @property
    def resident_bytes(self) -> int:
        return self._resident_bytes

    def _snapshot_manifest(self, root: Path) -> str:
        return phase2.canonical(phase2.file_manifest(root))

    def _ensure_manifest(self, root: Path, arm: str) -> None:
        root = root.resolve()
        current = self._snapshot_manifest(root)
        self._replace_counters(manifest_checks=self._counters.manifest_checks + 1)
        if self._root is None:
            self._root, self._arm, self._manifest = root, arm, current
            return
        if root != self._root or arm != self._arm:
            self.clear()
            self._root, self._arm, self._manifest = root, arm, current
            return
        if current != self._manifest:
            self.clear()
            raise CacheIntegrityError("representation manifest changed during cache residency")

    def _body_path(self, root: Path, body_hash: str, compressed: bool) -> Path:
        suffix = ".json.gz" if compressed else ".json"
        return root / "bodies" / f"{body_hash}{suffix}"

    def get(self, root: Path, body_hash: str, compressed: bool) -> Any:
        key = (body_hash, compressed)
        if key in self._entries:
            self._entries.move_to_end(key)
            self._replace_counters(cache_hits=self._counters.cache_hits + 1)
            return self._entries[key][0]

        path = self._body_path(root, body_hash, compressed)
        try:
            payload = path.read_bytes()
        except OSError as exc:
            raise CacheIntegrityError(f"cannot read evidence body {body_hash}: {exc}") from exc
        if compressed:
            try:
                payload = gzip.decompress(payload)
            except OSError as exc:
                raise CacheIntegrityError(f"cannot decompress evidence body {body_hash}: {exc}") from exc
        try:
            body = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CacheIntegrityError(f"invalid JSON evidence body {body_hash}") from exc
        if phase2.digest(body) != body_hash:
            raise CacheIntegrityError(f"evidence body hash mismatch for {body_hash}")

        frozen = _freeze(body)
        body_bytes = len(phase2.canonical(body).encode("utf-8"))
        self._replace_counters(
            body_loads=self._counters.body_loads + 1,
            parse_operations=self._counters.parse_operations + 1,
            cache_misses=self._counters.cache_misses + 1,
        )
        if body_bytes <= self.max_bytes:
            while self._entries and (
                len(self._entries) >= self.capacity
                or self._resident_bytes + body_bytes > self.max_bytes
            ):
                _, (_, evicted_bytes) = self._entries.popitem(last=False)
                self._resident_bytes -= evicted_bytes
                self._replace_counters(evictions=self._counters.evictions + 1)
            self._entries[key] = (frozen, body_bytes)
            self._entries.move_to_end(key)
            self._resident_bytes += body_bytes
        return frozen


def read_certificate_cached(
    records: list[dict[str, Any]],
    arm: str,
    root: Path,
    cache: ParsedBodyLRU,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Read D/E evidence with bounded body reuse and the original semantics."""

    if arm not in {"D_certificate", "E_certificate_gzip"}:
        raise ValueError(f"cached reader only supports certificate arms: {arm}")
    started = time.perf_counter_ns()
    compressed = arm.startswith("E_")
    cache._ensure_manifest(root, arm)
    cert_path = root / ("certificates.jsonl.gz" if compressed else "certificates.jsonl")
    try:
        cert_payload = cert_path.read_bytes()
        if compressed:
            cert_payload = gzip.decompress(cert_payload)
        certificates = [json.loads(line) for line in cert_payload.splitlines()]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        cache.clear()
        raise CacheIntegrityError(f"invalid certificate stream: {exc}") from exc

    retrieved: list[dict[str, Any]] = []
    for cert in certificates:
        body = cache.get(root, cert["body_hash"], compressed)
        retrieved.append(phase2.reconstructed_from_certificate(cert, body))

    cache._ensure_manifest(root, arm)
    if len(retrieved) != len(records):
        cache.clear()
        raise CacheIntegrityError(f"certificate count {len(retrieved)} != record count {len(records)}")
    stats = cache.counters().__dict__.copy()
    stats["retrieve_ns"] = time.perf_counter_ns() - started
    return retrieved, stats
