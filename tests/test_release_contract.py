from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import phase2_original as phase2
from delta_reader import CacheIntegrityError, EvidenceReader, ReaderConfig, read_reference


def make_representation(
    tmp: Path,
    *,
    seed: int = 29,
    size: int = 100,
    arm: str = "D_certificate",
    family: str = "moderate_reuse",
    directory_name: str | None = None,
):
    records = phase2.make_case(size, seed, family)
    root = tmp / (directory_name or arm)
    phase2.write_representation(records, arm, root)
    return records, root


class ReleaseContractTests(unittest.TestCase):
    def test_reference_and_lru_are_exact_and_preserve_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=30, family="high_reuse")
            expected = read_reference(records, "D_certificate", root)
            actual = EvidenceReader().read(records, "D_certificate", root)
            self.assertEqual(expected.records, actual.records)
            self.assertEqual(actual.audit["integrity_pass"], True)
            self.assertEqual({row["status"] for row in actual.records}, {"PASS", "FAIL", "ERROR"})
            self.assertEqual(actual.records[2]["first_divergence"], 3)
            self.assertEqual(
                actual.records[2]["candidate_reference"],
                records[2]["candidate_reference"],
            )

    def test_incomplete_and_error_statuses_are_not_collapsed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root_dir = Path(directory)
            incomplete_records = phase2.make_case(12, 11, "high_reuse")
            incomplete_root = root_dir / "incomplete"
            phase2.write_representation(incomplete_records, "D_certificate", incomplete_root)
            incomplete = EvidenceReader().read(incomplete_records, "D_certificate", incomplete_root)
            self.assertIn("INCOMPLETE", {row["status"] for row in incomplete.records})

            error_records = phase2.make_case(12, 29, "high_reuse")
            error_root = root_dir / "error"
            phase2.write_representation(error_records, "D_certificate", error_root)
            error = EvidenceReader().read(error_records, "D_certificate", error_root)
            self.assertIn("ERROR", {row["status"] for row in error.records})

    def test_reordered_json_serialization_remains_semantically_equivalent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=20)
            body_path = next((root / "bodies").glob("*.json"))
            body = json.loads(body_path.read_text(encoding="utf-8"))
            reordered = dict(reversed(list(body.items())))
            body_path.write_text(json.dumps(reordered, separators=(",", ":")), encoding="utf-8")
            result = EvidenceReader().read(records, "D_certificate", root)
            self.assertTrue(result.audit["integrity_pass"])

    def test_cache_reuses_duplicate_bodies_and_eviction_reloads(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=100)
            result = EvidenceReader(ReaderConfig(cache_capacity=2)).read(records, "D_certificate", root)
            self.assertGreater(result.counters["cache_hits"], 0)
            self.assertGreater(result.counters["evictions"], 0)
            self.assertGreater(result.counters["body_loads"], 2)
            self.assertTrue(result.audit["integrity_pass"])

    def test_manifest_change_invalidates_residency(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory))
            reader = EvidenceReader()
            reader.read(records, "D_certificate", root)
            (root / "certificates.index.jsonl").write_text(
                (root / "certificates.index.jsonl").read_text(encoding="utf-8") + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(CacheIntegrityError):
                reader.read(records, "D_certificate", root)

    def test_missing_body_hash_mismatch_and_malformed_stream_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=20)
            body_path = next((root / "bodies").glob("*.json"))
            body_path.unlink()
            with self.assertRaises(CacheIntegrityError):
                EvidenceReader().read(records, "D_certificate", root)

            records, root = make_representation(Path(directory), seed=11, size=20, directory_name="hash")
            body_path = next((root / "bodies").glob("*.json"))
            body_path.write_text("{}", encoding="utf-8")
            with self.assertRaises(CacheIntegrityError):
                EvidenceReader().read(records, "D_certificate", root)

            records, root = make_representation(Path(directory), seed=11, size=20, directory_name="malformed")
            (root / "certificates.jsonl").write_text("not-json\n", encoding="utf-8")
            with self.assertRaises(CacheIntegrityError):
                EvidenceReader().read(records, "D_certificate", root)

    def test_required_prefix_coverage_and_empty_stream(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=20)
            lines = (root / "certificates.jsonl").read_text(encoding="utf-8").splitlines()
            (root / "certificates.jsonl").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
            with self.assertRaises(CacheIntegrityError):
                EvidenceReader().read(records, "D_certificate", root)

            empty = Path(directory) / "empty"
            (empty / "bodies").mkdir(parents=True)
            (empty / "certificates.jsonl").write_text("", encoding="utf-8")
            (empty / "certificates.index.jsonl").write_text("", encoding="utf-8")
            result = EvidenceReader().read([], "D_certificate", empty)
            self.assertEqual(result.records, [])
            self.assertTrue(result.audit["integrity_pass"])

    def test_byte_budget_and_disable_cache(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=50)
            bounded = EvidenceReader(ReaderConfig(cache_max_bytes=1_024)).read(records, "D_certificate", root)
            self.assertLessEqual(bounded.counters["cache_resident_bytes"], 1_024)
            uncached = EvidenceReader(ReaderConfig(cache_enabled=False)).read(records, "D_certificate", root)
            self.assertFalse(uncached.counters["cache_enabled"])
            self.assertEqual(uncached.records, bounded.records)

    def test_invalid_configuration_and_arm_are_explicit(self) -> None:
        with self.assertRaises(ValueError):
            EvidenceReader(ReaderConfig(cache_capacity=0))
        with tempfile.TemporaryDirectory() as directory:
            records, root = make_representation(Path(directory), size=5)
            with self.assertRaises(ValueError):
                EvidenceReader().read(records, "A_full", root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
