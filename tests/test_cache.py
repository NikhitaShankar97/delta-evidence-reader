from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import phase2_original as phase2
from phase3_reader import CacheIntegrityError, ParsedBodyLRU, read_certificate_cached


def make_representation(tmp: Path, arm: str = "D_certificate", size: int = 1000):
    records = phase2.make_case(size, 29, "moderate_reuse")
    root = tmp / arm
    phase2.write_representation(records, arm, root)
    return records, root


def normalize(items):
    return [json.loads(phase2.canonical(item)) for item in items]


class CacheContractTests(unittest.TestCase):
    def test_d_cache_is_exact_and_loads_each_body_once(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d))
            expected, _ = phase2.read_representation(records, "D_certificate", root)
            cache = ParsedBodyLRU(capacity=32)
            actual, stats = read_certificate_cached(records, "D_certificate", root, cache)
            self.assertEqual(normalize(expected), normalize(actual))
            self.assertTrue(phase2.audit(records, normalize(actual))["integrity_pass"])
            self.assertEqual(stats["body_loads"], 32)
            self.assertEqual(stats["parse_operations"], 32)
            self.assertEqual(stats["cache_hits"], 968)
            self.assertEqual(stats["evictions"], 0)

    def test_warm_read_reuses_entries_without_reducing_integrity_checks(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d))
            cache = ParsedBodyLRU(capacity=32)
            first, before = read_certificate_cached(records, "D_certificate", root, cache)
            second, after = read_certificate_cached(records, "D_certificate", root, cache)
            self.assertEqual(normalize(first), normalize(second))
            self.assertEqual(after["body_loads"], before["body_loads"])
            self.assertEqual(after["parse_operations"], before["parse_operations"])
            self.assertGreater(after["cache_hits"], before["cache_hits"])
            self.assertEqual(after["manifest_checks"], before["manifest_checks"] + 2)

    def test_lru_eviction_reloads_and_remains_exact(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d), size=100)
            cache = ParsedBodyLRU(capacity=2)
            actual, stats = read_certificate_cached(records, "D_certificate", root, cache)
            self.assertEqual(normalize(actual), normalize(records))
            self.assertGreater(stats["evictions"], 0)
            self.assertGreater(stats["body_loads"], 2)
            self.assertTrue(phase2.audit(records, normalize(actual))["integrity_pass"])

    def test_byte_budget_is_enforced(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d), size=100)
            cache = ParsedBodyLRU(capacity=32, max_bytes=1024)
            actual, _ = read_certificate_cached(records, "D_certificate", root, cache)
            self.assertEqual(normalize(actual), normalize(records))
            self.assertLessEqual(cache.resident_bytes, 1024)

    def test_corruption_after_warm_read_is_rejected_not_served_stale(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d))
            cache = ParsedBodyLRU(capacity=32)
            read_certificate_cached(records, "D_certificate", root, cache)
            body_path = next((root / "bodies").glob("*.json"))
            body_path.write_text("{}", encoding="utf-8")
            with self.assertRaises(CacheIntegrityError):
                read_certificate_cached(records, "D_certificate", root, cache)

    def test_missing_body_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d))
            cache = ParsedBodyLRU(capacity=32)
            body_path = next((root / "bodies").glob("*.json"))
            body_path.unlink()
            with self.assertRaises(CacheIntegrityError):
                read_certificate_cached(records, "D_certificate", root, cache)

    def test_gzip_certificate_arm_preserves_statuses_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            records, root = make_representation(Path(d), arm="E_certificate_gzip", size=100)
            cache = ParsedBodyLRU(capacity=32)
            actual, stats = read_certificate_cached(records, "E_certificate_gzip", root, cache)
            normalized = normalize(actual)
            self.assertEqual(normalized, normalize(records))
            self.assertEqual({r["status"] for r in normalized}, {r["status"] for r in records})
            self.assertTrue(phase2.audit(records, normalized)["integrity_pass"])
            self.assertEqual(stats["cache_misses"], stats["body_loads"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
