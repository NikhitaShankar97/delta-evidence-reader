"""Deterministic evidence-representation scaling experiment.

The experiment compares five storage representations over the same canonical
verification records. It measures representation lifecycle cost and checks
that every arm reconstructs the canonical evidence exactly. It does not run a
model or claim a new verification algorithm.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import shutil
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import Any


PROTOCOL_VERSION = "phase2-evidence-scaling-0.1.0"
GENERATOR_VERSION = "phase2-generator-v1"
VERIFIER_VERSION = "python-reference-v1"
IMAGE_DIGEST = "sha256:6f9a6ebcb57bf1c11cd2715a1050fe70e576649ce8dfa2cd38a084ad72f11a9a"
SCALES = [100, 1000, 10000, 100000]
SEEDS = [11, 29]
FAMILIES = ["high_reuse", "moderate_reuse", "low_reuse"]
ARMS = ["A_full", "B_gzip", "C_cas", "D_certificate", "E_certificate_gzip"]
OUTCOME_RANK = {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2, "ERROR": 3}


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def byte_digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def make_case(size: int, seed: int, family: str) -> list[dict[str, Any]]:
    rng = random.Random(seed * 1009 + size * 17 + len(family))
    if family == "high_reuse":
        period = 5
        first_divergence_prefix = 3
    elif family == "moderate_reuse":
        period = 31
        first_divergence_prefix = max(3, size // 2)
    else:
        period = max(2, size // 2)
        first_divergence_prefix = max(3, int(size * 0.8))
    interruption_prefix = max(4, size // 3) if seed == 11 else None
    error_prefix = max(5, size // 2) if seed == 29 else None
    mutations = [
        "insert",
        "duplicate_delivery",
        "update",
        "correction",
        "tombstone",
        "retraction",
        "late_arrival",
        "cross_partition",
        "heartbeat",
    ]
    records: list[dict[str, Any]] = []
    for prefix in range(1, size + 1):
        mutation = mutations[(prefix + seed) % len(mutations)]
        partition = f"p{(prefix + seed) % 11}"
        entity = f"entity-{(prefix + seed) % max(3, min(97, size))}"
        if prefix == interruption_prefix:
            status = "INCOMPLETE"
            evaluated = False
            reason = "interrupted"
        elif prefix > (interruption_prefix or size + 1):
            status = "INCOMPLETE"
            evaluated = False
            reason = "not_executed_after_interruption"
        elif prefix == error_prefix:
            status = "ERROR"
            evaluated = False
            reason = "evaluator_failure"
        elif prefix > (error_prefix or size + 1):
            status = "ERROR"
            evaluated = False
            reason = "not_executed_after_evaluator_failure"
        elif prefix >= first_divergence_prefix:
            status = "FAIL"
            evaluated = True
            reason = "mismatch"
        else:
            status = "PASS"
            evaluated = True
            reason = "verified"
        bucket = prefix % period
        expected_amount = 100 + (bucket * 7) + (seed % 13)
        observed_amount = expected_amount + (1 if status == "FAIL" else 0)
        if not evaluated:
            observed_value: int | None = None
        else:
            observed_value = observed_amount
        mutation_identity = {
            "seed": seed,
            "prefix": prefix,
            "mutation": mutation,
            "partition": partition,
            "entity": entity,
            "nonce": rng.randrange(0, 2**31),
        }
        record_first_divergence = first_divergence_prefix if prefix >= first_divergence_prefix else None
        body = {
            "status": status,
            "candidate_reference": {
                "candidate_hash": digest({"candidate": "synthetic-candidate-v1"}),
                "reference_hash": digest({"reference": "synthetic-independent-reference-v1"}),
                "expected_value": expected_amount if evaluated else None,
                "observed_value": observed_value,
            },
            "outcome_precedence": OUTCOME_RANK[status],
            "first_divergence": record_first_divergence,
        }
        record = {
            "schema_version": "evidence-record-v2",
            "prefix": prefix,
            "status": status,
            "coverage": {
                "required_prefix": prefix,
                "evaluated": evaluated,
                "reason": reason,
            },
            "candidate_reference": body["candidate_reference"],
            "outcome_precedence": body["outcome_precedence"],
            "first_divergence": record_first_divergence,
            "input_identity": {
                "history_seed": seed,
                "mutation_digest": digest(mutation_identity),
                "partition": partition,
                "entity": entity,
            },
            "provenance": {
                "workload_family": family,
                "seed": seed,
                "generator_version": GENERATOR_VERSION,
                "verifier_version": VERIFIER_VERSION,
            },
            "integrity_hash": None,
            "reuse_claim": {"mode": "verified", "source_prefix": None},
        }
        record["integrity_hash"] = digest({k: v for k, v in record.items() if k != "integrity_hash"})
        records.append(record)
    return records


def body_of(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": record["status"],
        "candidate_reference": record["candidate_reference"],
        "outcome_precedence": record["outcome_precedence"],
        "first_divergence": record["first_divergence"],
    }


def reconstructed_from_certificate(cert: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    record = {
        "schema_version": cert["schema_version"],
        "prefix": cert["prefix"],
        "status": body["status"],
        "coverage": cert["coverage"],
        "candidate_reference": body["candidate_reference"],
        "outcome_precedence": body["outcome_precedence"],
        "first_divergence": body["first_divergence"],
        "input_identity": cert["input_identity"],
        "provenance": cert["provenance"],
        "integrity_hash": cert["integrity_hash"],
        "reuse_claim": cert["reuse_claim"],
    }
    return record


def file_bytes(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def file_manifest(root: Path) -> list[dict[str, Any]]:
    result = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            result.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    return result


def write_line_index(index_path: Path, rows: list[dict[str, Any]]) -> None:
    index_path.write_text("".join(canonical(row) + "\n" for row in rows), encoding="utf-8")


def write_representation(records: list[dict[str, Any]], arm: str, root: Path) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    index: list[dict[str, Any]] = []
    unique_objects = 0
    reused_objects = 0
    compression_ns = 0
    serialization_start = time.perf_counter_ns()
    if arm == "A_full":
        data_path = root / "records.jsonl"
        index_path = root / "records.index.jsonl"
        with data_path.open("wb") as data:
            for record in records:
                payload = canonical(record).encode("utf-8")
                offset = data.tell()
                data.write(payload + b"\n")
                index.append({"prefix": record["prefix"], "offset": offset, "length": len(payload) + 1})
        write_line_index(index_path, index)
        unique_objects = len(records)
    elif arm == "B_gzip":
        data_path = root / "records.gzipmembers"
        index_path = root / "records.index.jsonl"
        with data_path.open("wb") as data:
            for record in records:
                payload = canonical(record).encode("utf-8")
                start = time.perf_counter_ns()
                encoded = gzip.compress(payload, mtime=0)
                compression_ns += time.perf_counter_ns() - start
                offset = data.tell()
                data.write(encoded)
                index.append({"prefix": record["prefix"], "offset": offset, "length": len(encoded)})
        write_line_index(index_path, index)
        unique_objects = len(records)
    elif arm == "C_cas":
        objects = root / "objects"
        objects.mkdir()
        index_path = root / "prefix.index.jsonl"
        for record in records:
            payload = canonical(record).encode("utf-8")
            object_hash = byte_digest(payload)
            object_path = objects / f"{object_hash}.json"
            if object_path.exists():
                reused_objects += 1
            else:
                object_path.write_bytes(payload)
                unique_objects += 1
            index.append({"prefix": record["prefix"], "object_hash": object_hash})
        write_line_index(index_path, index)
    elif arm in {"D_certificate", "E_certificate_gzip"}:
        bodies = root / "bodies"
        bodies.mkdir()
        cert_path = root / ("certificates.jsonl.gz" if arm.startswith("E_") else "certificates.jsonl")
        index_path = root / "certificates.index.jsonl"
        cert_lines: list[bytes] = []
        seen: set[str] = set()
        for record in records:
            body = body_of(record)
            body_hash = digest(body)
            compressed = arm.startswith("E_")
            suffix = ".json.gz" if compressed else ".json"
            body_path = bodies / f"{body_hash}{suffix}"
            if body_hash in seen:
                reused_objects += 1
            else:
                seen.add(body_hash)
                unique_objects += 1
                payload = canonical(body).encode("utf-8")
                if compressed:
                    start = time.perf_counter_ns()
                    payload = gzip.compress(payload, mtime=0)
                    compression_ns += time.perf_counter_ns() - start
                body_path.write_bytes(payload)
            certificate = {
                "schema_version": record["schema_version"],
                "prefix": record["prefix"],
                "coverage": record["coverage"],
                "input_identity": record["input_identity"],
                "provenance": record["provenance"],
                "integrity_hash": record["integrity_hash"],
                "reuse_claim": record["reuse_claim"],
                "body_hash": body_hash,
            }
            line = (canonical(certificate) + "\n").encode("utf-8")
            cert_lines.append(line)
            index.append({"prefix": record["prefix"], "body_hash": body_hash, "line": len(cert_lines) - 1})
        cert_payload = b"".join(cert_lines)
        if arm.startswith("E_"):
            start = time.perf_counter_ns()
            cert_payload = gzip.compress(cert_payload, mtime=0)
            compression_ns += time.perf_counter_ns() - start
        cert_path.write_bytes(cert_payload)
        write_line_index(index_path, index)
    else:
        raise ValueError(f"unknown arm: {arm}")
    return {
        "serialization_ns": time.perf_counter_ns() - serialization_start,
        "compression_ns": compression_ns,
        "unique_objects": unique_objects,
        "reused_objects": reused_objects,
        "stored_bytes": file_bytes(root),
        "file_manifest": file_manifest(root),
    }


def read_representation(records: list[dict[str, Any]], arm: str, root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    retrieve_start = time.perf_counter_ns()
    if arm == "A_full":
        raw = (root / "records.jsonl").read_bytes().splitlines()
        payloads = raw
        retrieved = [json.loads(payload) for payload in payloads]
    elif arm == "B_gzip":
        data = (root / "records.gzipmembers").open("rb")
        index = [json.loads(line) for line in (root / "records.index.jsonl").read_text(encoding="utf-8").splitlines()]
        retrieved = []
        for row in index:
            data.seek(int(row["offset"]))
            encoded = data.read(int(row["length"]))
            retrieved.append(json.loads(gzip.decompress(encoded)))
        data.close()
    elif arm == "C_cas":
        index = [json.loads(line) for line in (root / "prefix.index.jsonl").read_text(encoding="utf-8").splitlines()]
        retrieved = []
        for row in index:
            retrieved.append(json.loads((root / "objects" / f"{row['object_hash']}.json").read_text(encoding="utf-8")))
    elif arm in {"D_certificate", "E_certificate_gzip"}:
        compressed = arm.startswith("E_")
        cert_path = root / ("certificates.jsonl.gz" if compressed else "certificates.jsonl")
        cert_payload = cert_path.read_bytes()
        if compressed:
            cert_payload = gzip.decompress(cert_payload)
        certificates = [json.loads(line) for line in cert_payload.splitlines()]
        retrieved = []
        for cert in certificates:
            suffix = ".json.gz" if compressed else ".json"
            body_payload = (root / "bodies" / f"{cert['body_hash']}{suffix}").read_bytes()
            if compressed:
                body_payload = gzip.decompress(body_payload)
            body = json.loads(body_payload)
            retrieved.append(reconstructed_from_certificate(cert, body))
    else:
        raise ValueError(f"unknown arm: {arm}")
    return retrieved, {"retrieve_ns": time.perf_counter_ns() - retrieve_start}


def audit(records: list[dict[str, Any]], reconstructed: list[dict[str, Any]]) -> dict[str, Any]:
    start = time.perf_counter_ns()
    failures: list[str] = []
    if len(records) != len(reconstructed):
        failures.append(f"count:{len(reconstructed)}!={len(records)}")
    for expected, actual in zip(records, reconstructed):
        if expected != actual:
            failures.append(f"record:{expected['prefix']}")
        without_hash = {k: v for k, v in actual.items() if k != "integrity_hash"}
        if digest(without_hash) != actual.get("integrity_hash"):
            failures.append(f"hash:{actual.get('prefix')}")
        required = {
            "schema_version", "prefix", "status", "coverage", "candidate_reference",
            "outcome_precedence", "first_divergence", "input_identity", "provenance",
            "integrity_hash", "reuse_claim",
        }
        if set(actual) != required:
            failures.append(f"fields:{actual.get('prefix')}")
    return {
        "audit_ns": time.perf_counter_ns() - start,
        "integrity_pass": not failures,
        "integrity_failures": failures[:20],
        "integrity_failure_count": len(failures),
        "reconstructed_digest": digest(reconstructed),
    }


def measure_case(records: list[dict[str, Any]], case_meta: dict[str, Any], arm: str, repeat: int, tmp_root: Path) -> dict[str, Any]:
    case_dir = Path(tempfile.mkdtemp(prefix=f"{case_meta['case_id']}-{arm}-{repeat}-", dir=tmp_root))
    try:
        tracemalloc.start()
        before_rss = 0
        write = write_representation(records, arm, case_dir)
        reconstructed, retrieve = read_representation(records, arm, case_dir)
        reconstruct_start = time.perf_counter_ns()
        # Parsing/reassembly occurs in read_representation. This explicit
        # normalization measures the canonical reconstruction boundary.
        reconstructed = [json.loads(canonical(item)) for item in reconstructed]
        reconstruct_ns = time.perf_counter_ns() - reconstruct_start
        audit_result = audit(records, reconstructed)
        _, peak_traced = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_rss = 0
        try:
            import resource

            peak_rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        except Exception:
            pass
        lifecycle_ns = write["serialization_ns"] + retrieve["retrieve_ns"] + reconstruct_ns + audit_result["audit_ns"]
        return {
            **case_meta,
            "arm": arm,
            "repeat": repeat,
            "integrity": audit_result,
            "stored_bytes": write["stored_bytes"],
            "stored_file_count": len(write["file_manifest"]),
            "stored_file_manifest": write["file_manifest"],
            "unique_objects": write["unique_objects"],
            "reused_objects": write["reused_objects"],
            "serialization_ns": write["serialization_ns"],
            "compression_ns": write["compression_ns"],
            "retrieve_ns": retrieve["retrieve_ns"],
            "reconstruct_ns": reconstruct_ns,
            "audit_ns": audit_result["audit_ns"],
            "lifecycle_ns": lifecycle_ns,
            "peak_tracemalloc_bytes": peak_traced,
            "peak_rss_units": peak_rss,
            "resource_note": "ru_maxrss units are platform-dependent; Linux container reports KB",
            "before_rss": before_rss,
        }
    finally:
        shutil.rmtree(case_dir, ignore_errors=True)


def case_meta(size: int, seed: int, family: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    status_counts: dict[str, int] = {}
    for record in records:
        status_counts[record["status"]] = status_counts.get(record["status"], 0) + 1
    return {
        "case_id": f"{family}-n{size}-s{seed}",
        "size": size,
        "seed": seed,
        "family": family,
        "generator_version": GENERATOR_VERSION,
        "canonical_record_count": len(records),
        "canonical_digest": digest(records),
        "status_counts": status_counts,
    }


def summarize(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in raw:
        groups.setdefault((row["case_id"], row["arm"]), []).append(row)
    result = []
    for (case_id, arm), rows in sorted(groups.items()):
        def med(key: str) -> float:
            return statistics.median(row[key] for row in rows) / 1e6 if key.endswith("_ns") else statistics.median(row[key] for row in rows)

        result.append(
            {
                "case_id": case_id,
                "arm": arm,
                "repeats": len(rows),
                "integrity_failures": sum(row["integrity"]["integrity_failure_count"] for row in rows),
                "median_stored_bytes": int(med("stored_bytes")),
                "median_lifecycle_ms": med("lifecycle_ns"),
                "min_lifecycle_ms": min(row["lifecycle_ns"] for row in rows) / 1e6,
                "max_lifecycle_ms": max(row["lifecycle_ns"] for row in rows) / 1e6,
                "median_serialization_ms": med("serialization_ns"),
                "median_compression_ms": med("compression_ns"),
                "median_retrieve_ms": med("retrieve_ns"),
                "median_reconstruct_ms": med("reconstruct_ns"),
                "median_audit_ms": med("audit_ns"),
                "median_peak_tracemalloc_bytes": int(med("peak_tracemalloc_bytes")),
                "median_unique_objects": int(med("unique_objects")),
                "median_reused_objects": int(med("reused_objects")),
            }
        )
    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("\n", encoding="utf-8")
        return
    keys = list(rows[0])
    def csv_cell(value: Any) -> str:
        text = str(value)
        if any(ch in text for ch in [",", "\n", '"']):
            return '"' + text.replace('"', '""') + '"'
        return text
    path.write_text(
        ",".join(keys) + "\n" + "\n".join(",".join(csv_cell(row.get(key, "")) for key in keys) for row in rows) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("."))
    parser.add_argument("--max-scale", type=int, default=100000)
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix="phase2-representations-", dir=out))
    raw: list[dict[str, Any]] = []
    manifest: list[dict[str, Any]] = []
    repetitions = {100: 3, 1000: 3, 10000: 3, 100000: 1}
    compressors = {"gzip": "stdlib", "zstd": "unavailable"}
    try:
        try:
            import zstandard  # type: ignore  # noqa: F401

            compressors["zstd"] = "available-but-not-used-in-mandatory-arms"
        except Exception:
            pass
        for size in SCALES:
            if size > args.max_scale:
                continue
            for seed in SEEDS:
                for family in FAMILIES:
                    records = make_case(size, seed, family)
                    meta = case_meta(size, seed, family, records)
                    manifest.append({**meta, "status_counts": meta["status_counts"]})
                    for arm in ARMS:
                        for repeat in range(1, repetitions[size] + 1):
                            row = measure_case(records, meta, arm, repeat, tmp_root)
                            raw.append(row)
                            print(json.dumps({"case": meta["case_id"], "arm": arm, "repeat": repeat, "integrity": row["integrity"]["integrity_pass"]}), flush=True)
                            if not row["integrity"]["integrity_pass"]:
                                raise RuntimeError(f"integrity gate failed: {meta['case_id']} {arm}")
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    (out / "WORKLOAD_MANIFEST.json").write_text(canonical({"generator_version": GENERATOR_VERSION, "scales": SCALES, "seeds": SEEDS, "families": FAMILIES, "cases": manifest}) + "\n", encoding="utf-8")
    (out / "RAW_RESULTS.jsonl").write_text("".join(canonical(row) + "\n" for row in raw), encoding="utf-8")
    (out / "RUN_SUMMARIES.json").write_text(canonical(summarize(raw)) + "\n", encoding="utf-8")
    (out / "ENVIRONMENT.json").write_text(canonical({"python": platform.python_version(), "platform": platform.platform(), "image_digest": IMAGE_DIGEST, "network": "none", "compressors": compressors, "protocol": PROTOCOL_VERSION}) + "\n", encoding="utf-8")
    print(canonical({"rows": len(raw), "cases": len(manifest), "compressors": compressors}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
