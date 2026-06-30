#!/usr/bin/env python3
"""Build QuantumVisBench v2 with multiple QSE analytics schemas.

v2 keeps the QASM-derived static table but adds deterministic synthetic
transpilation, backend-calibration, and execution-trial tables. These tables are
not claimed to be real hardware measurements. They are controlled, reproducible
QSE-like artifacts for testing whether an NL2Vis system grounds answerability
and metric choice in the active schema rather than in template keywords.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from pathlib import Path


SEED = 20260624 + 2

SCHEMA_FIELDS = {
    "qasm_static": [
        "circuit_id",
        "scale",
        "algorithm_family",
        "algorithm_prefix",
        "circuit_variant",
        "num_qubits",
        "operation_count",
        "two_qubit_count",
        "approx_depth",
        "gate_density",
        "two_qubit_share",
    ],
    "transpilation_runs": [
        "run_id",
        "circuit_id",
        "algorithm_family",
        "scale",
        "backend",
        "compiler",
        "sdk_name",
        "sdk_version",
        "optimization_level",
        "transpilation_time_ms",
        "initial_depth",
        "final_depth",
        "routing_overhead",
        "final_two_qubit_count",
        "transpile_success",
    ],
    "backend_calibrations": [
        "backend",
        "calibration_date",
        "num_qubits",
        "median_error_rate",
        "readout_error",
        "t1_us",
        "t2_us",
        "quantum_volume",
        "topology_degree",
        "queue_time_min",
    ],
    "execution_trials": [
        "job_id",
        "circuit_id",
        "algorithm_family",
        "scale",
        "backend",
        "shots",
        "success_probability",
        "fidelity",
        "error_mitigation",
        "mitigation_gain",
        "queue_time_min",
        "execution_time_ms",
        "job_status",
    ],
}

METRIC_LABELS = {
    "num_qubits": "qubit count",
    "operation_count": "operation count",
    "two_qubit_count": "two-qubit gate count",
    "approx_depth": "approximate circuit depth",
    "gate_density": "gate density",
    "two_qubit_share": "two-qubit gate share",
    "transpilation_time_ms": "transpilation runtime",
    "final_depth": "final circuit depth",
    "routing_overhead": "routing overhead",
    "final_two_qubit_count": "final two-qubit gate count",
    "median_error_rate": "backend error rate",
    "readout_error": "readout error",
    "t1_us": "T1 coherence time",
    "t2_us": "T2 coherence time",
    "quantum_volume": "quantum volume",
    "topology_degree": "hardware topology degree",
    "queue_time_min": "queue waiting time",
    "success_probability": "shot-level success probability",
    "fidelity": "execution fidelity",
    "mitigation_gain": "error mitigation improvement",
    "execution_time_ms": "execution time",
}

GROUP_LABELS = {
    "algorithm_family": "algorithm family",
    "algorithm_prefix": "algorithm prefix",
    "scale": "benchmark scale",
    "circuit_variant": "raw/transpiled variant",
    "backend": "backend",
    "compiler": "compiler",
    "sdk_version": "SDK version",
    "optimization_level": "optimization level",
    "error_mitigation": "mitigation setting",
    "job_status": "job status",
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def stable_float(text: str, low: float, high: float) -> float:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    value = int(digest[:12], 16) / 0xFFFFFFFFFFFF
    return low + (high - low) * value


def load_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")


def qasm_static_rows(qasm_rows: list[dict]) -> list[dict]:
    rows = []
    for row in qasm_rows:
        item = {}
        for field in SCHEMA_FIELDS["qasm_static"]:
            item[field] = row[field]
        rows.append(item)
    return rows


def synthetic_tables(qasm_rows: list[dict]) -> dict[str, list[dict]]:
    rng = random.Random(SEED)
    backends = ["ibm_oslo", "ibm_lagos", "rigetti_aspen", "ionq_harmony"]
    compilers = ["qiskit", "tket", "cirq"]
    sdk_versions = ["0.45", "0.46", "1.0", "1.1"]
    tables = {"qasm_static": qasm_static_rows(qasm_rows), "transpilation_runs": [], "backend_calibrations": [], "execution_trials": []}

    for backend in backends:
        for month in range(1, 7):
            key = f"{backend}-{month}"
            rowspec = {
                "backend": backend,
                "calibration_date": f"2026-{month:02d}-15",
                "num_qubits": int(stable_float(key + "q", 16, 128)),
                "median_error_rate": round(stable_float(key + "err", 0.001, 0.035), 6),
                "readout_error": round(stable_float(key + "read", 0.005, 0.08), 6),
                "t1_us": round(stable_float(key + "t1", 20, 180), 3),
                "t2_us": round(stable_float(key + "t2", 15, 160), 3),
                "quantum_volume": int(stable_float(key + "qv", 16, 2048)),
                "topology_degree": round(stable_float(key + "deg", 2, 7), 3),
                "queue_time_min": round(stable_float(key + "queue", 0.5, 90), 3),
            }
            tables["backend_calibrations"].append(rowspec)

    sample_rows = rng.sample(qasm_rows, min(160, len(qasm_rows)))
    run_id = 1
    job_id = 1
    for row in sample_rows:
        family = row["algorithm_family"]
        scale = row["scale"]
        circuit_id = row["circuit_id"]
        init_depth = int(row["approx_depth"])
        twoq = int(row["two_qubit_count"])
        for compiler in compilers:
            for opt in [0, 1, 2, 3]:
                backend = rng.choice(backends)
                key = f"{circuit_id}-{compiler}-{opt}-{backend}"
                factor = stable_float(key + "depth", 0.42, 1.15)
                final_depth = max(1, int(init_depth * factor))
                routing = max(0.0, (final_depth - init_depth) / max(init_depth, 1))
                tables["transpilation_runs"].append(
                    {
                        "run_id": f"tr_{run_id:05d}",
                        "circuit_id": circuit_id,
                        "algorithm_family": family,
                        "scale": scale,
                        "backend": backend,
                        "compiler": compiler,
                        "sdk_name": compiler,
                        "sdk_version": rng.choice(sdk_versions),
                        "optimization_level": opt,
                        "transpilation_time_ms": round(stable_float(key + "time", 4, 6500), 3),
                        "initial_depth": init_depth,
                        "final_depth": final_depth,
                        "routing_overhead": round(routing, 6),
                        "final_two_qubit_count": max(0, int(twoq * stable_float(key + "twoq", 0.75, 1.8))),
                        "transpile_success": stable_float(key + "succ", 0, 1) > 0.04,
                    }
                )
                run_id += 1
        for backend in rng.sample(backends, 2):
            for mitigation in ["none", "zne"]:
                key = f"{circuit_id}-{backend}-{mitigation}"
                base_success = stable_float(key + "success", 0.45, 0.98)
                gain = 0.0 if mitigation == "none" else stable_float(key + "gain", 0.005, 0.12)
                tables["execution_trials"].append(
                    {
                        "job_id": f"job_{job_id:05d}",
                        "circuit_id": circuit_id,
                        "algorithm_family": family,
                        "scale": scale,
                        "backend": backend,
                        "shots": rng.choice([512, 1024, 2048, 4096]),
                        "success_probability": round(min(0.999, base_success + gain), 6),
                        "fidelity": round(stable_float(key + "fid", 0.55, 0.995), 6),
                        "error_mitigation": mitigation,
                        "mitigation_gain": round(gain, 6),
                        "queue_time_min": round(stable_float(key + "queue", 0.2, 120), 3),
                        "execution_time_ms": round(stable_float(key + "exec", 10, 2500), 3),
                        "job_status": "success" if stable_float(key + "status", 0, 1) > 0.08 else "failed",
                    }
                )
                job_id += 1

    return tables


def make_intent(task: str, chart: str, metric: str | None, group_by: str, filt: dict, answerable: bool, reason: str) -> dict:
    return {
        "task_type": task,
        "chart_type": chart,
        "metric": metric,
        "group_by": group_by,
        "filter": filt,
        "answerable": answerable,
        "reason": reason,
    }


def add(records: list[dict], table: str, family: str, query: str, intent: dict) -> None:
    records.append(
        {
            "id": f"qvis_v2_{len(records) + 1:05d}",
            "template_family": family,
            "focus_family": intent.get("filter", {}).get("algorithm_family", ""),
            "query": query,
            "schema": {"table": table, "fields": SCHEMA_FIELDS[table]},
            "gold_intent": intent,
        }
    )


def build_records(tables: dict[str, list[dict]], target_size: int) -> list[dict]:
    rng = random.Random(SEED + 99)
    records: list[dict] = []
    families = sorted({row["algorithm_family"] for row in tables["qasm_static"]})
    scales = sorted({row["scale"] for row in tables["qasm_static"]})
    backends = sorted({row["backend"] for row in tables["backend_calibrations"]})
    compilers = sorted({row["compiler"] for row in tables["transpilation_runs"]})

    schema_metrics = {
        table: [field for field in fields if field in METRIC_LABELS]
        for table, fields in SCHEMA_FIELDS.items()
    }
    schema_groups = {
        table: [field for field in fields if field in GROUP_LABELS]
        for table, fields in SCHEMA_FIELDS.items()
    }

    for table, metrics in schema_metrics.items():
        for metric in metrics:
            label = METRIC_LABELS[metric]
            for group in schema_groups[table]:
                group_label = GROUP_LABELS[group]
                add(
                    records,
                    table,
                    "v2_compare_supported",
                    f"In the {table} table, compare median {label} by {group_label}.",
                    make_intent("compare", "bar", metric, group, {}, True, "The metric and grouping field are present in the active schema."),
                )
                add(
                    records,
                    table,
                    "v2_rank_supported",
                    f"Using {table}, rank {group_label} by {label}.",
                    make_intent("rank", "bar", metric, group, {}, True, "The metric and grouping field are present in the active schema."),
                )
            add(
                records,
                table,
                "v2_distribution_supported",
                f"For {table}, show the distribution of {label}.",
                make_intent("distribution", "histogram", metric, "none", {}, True, "The metric is present in the active schema."),
            )

    for family in rng.sample(families, min(80, len(families))):
        add(
            records,
            "transpilation_runs",
            "v2_family_filter_runtime",
            f"For {family}, compare transpilation runtime across compilers.",
            make_intent("compare", "bar", "transpilation_time_ms", "compiler", {"algorithm_family": family}, True, "Family, runtime, and compiler fields are present."),
        )
        add(
            records,
            "execution_trials",
            "v2_family_filter_execution",
            f"For {family}, show execution fidelity by backend.",
            make_intent("compare", "bar", "fidelity", "backend", {"algorithm_family": family}, True, "Family, fidelity, and backend fields are present."),
        )

    for backend in backends:
        add(
            records,
            "backend_calibrations",
            "v2_backend_filter_calibration",
            f"For {backend}, plot backend error rate over calibration date.",
            make_intent("compare", "line", "median_error_rate", "calibration_date", {"backend": backend}, True, "Backend, date, and error-rate fields are present."),
        )
        add(
            records,
            "execution_trials",
            "v2_backend_filter_execution",
            f"For {backend}, compare queue waiting time by mitigation setting.",
            make_intent("compare", "bar", "queue_time_min", "error_mitigation", {"backend": backend}, True, "Backend, queue, and mitigation fields are present."),
        )

    for compiler in compilers:
        add(
            records,
            "transpilation_runs",
            "v2_compiler_filter",
            f"For compiler {compiler}, show routing overhead by optimization level.",
            make_intent("compare", "bar", "routing_overhead", "optimization_level", {"compiler": compiler}, True, "Compiler, routing, and optimization fields are present."),
        )

    relationship_pairs = [
        ("qasm_static", "num_qubits", "approx_depth"),
        ("transpilation_runs", "transpilation_time_ms", "final_depth"),
        ("backend_calibrations", "median_error_rate", "queue_time_min"),
        ("execution_trials", "success_probability", "fidelity"),
    ]
    for table, x, y in relationship_pairs:
        add(
            records,
            table,
            "v2_relationship_supported",
            f"In {table}, plot the relationship between {METRIC_LABELS[x]} and {METRIC_LABELS[y]}.",
            make_intent("relationship", "scatter", y, "none", {"x": x}, True, "Both variables are present in the active schema."),
        )

    # Cross-schema unsupported cases. Some phrases are supported elsewhere, but
    # not in the active schema.
    for table in SCHEMA_FIELDS:
        absent_metrics = [m for m in METRIC_LABELS if m not in SCHEMA_FIELDS[table]]
        for metric in rng.sample(absent_metrics, min(18, len(absent_metrics))):
            label = METRIC_LABELS[metric]
            group = rng.choice([g for g in GROUP_LABELS if g not in ("algorithm_prefix", "circuit_variant")])
            filt = {}
            if "algorithm_family" in SCHEMA_FIELDS[table] and rng.random() < 0.35:
                filt["algorithm_family"] = rng.choice(families)
            if "backend" in SCHEMA_FIELDS[table] and rng.random() < 0.35:
                filt["backend"] = rng.choice(backends)
            add(
                records,
                table,
                "v2_cross_schema_unsupported",
                f"Using {table}, compare {label} by {GROUP_LABELS.get(group, group)}.",
                make_intent("unsupported", "none", metric, group, filt, False, "The requested metric is not present in the active schema, even if it appears in another QSE table."),
            )

    adversarial = [
        (
            "qasm_static",
            "v2_negated_backend",
            "Without using backend calibration data, compare circuit depth by algorithm family.",
            make_intent("compare", "bar", "approx_depth", "algorithm_family", {}, True, "The query explicitly asks not to use backend data and the static metric is present."),
        ),
        (
            "backend_calibrations",
            "v2_negated_runtime",
            "Do not plot transpilation runtime; show backend error rate by backend.",
            make_intent("compare", "bar", "median_error_rate", "backend", {}, True, "The requested plotted metric is backend error rate, not the negated runtime phrase."),
        ),
        (
            "execution_trials",
            "v2_synonym_mitigation",
            "For ZNE jobs, compare the improvement from mitigation across backends.",
            make_intent("compare", "bar", "mitigation_gain", "backend", {"error_mitigation": "zne"}, True, "ZNE maps to the mitigation setting and mitigation gain is present."),
        ),
        (
            "transpilation_runs",
            "v2_schema_switch_unsupported",
            "In transpilation runs, plot execution fidelity by backend.",
            make_intent("unsupported", "none", "fidelity", "backend", {}, False, "Execution fidelity belongs to execution trials, not transpilation runs."),
        ),
    ]
    for item in adversarial:
        add(records, item[0], item[1], item[2], item[3])

    while len(records) < target_size:
        source = rng.choice(records)
        query = source["query"]
        lead = rng.choice(["Could you", "For the dashboard,", "As a quick QA check,", "I need a chart that"])
        if lead.endswith("that"):
            query = f"{lead} {query[0].lower()}{query[1:]}"
        else:
            query = f"{lead} {query[0].lower()}{query[1:]}"
        add(records, source["schema"]["table"], source["template_family"] + "_paraphrase", query, dict(source["gold_intent"]))

    rng.shuffle(records)
    selected = records[:target_size]
    for idx, record in enumerate(selected, start=1):
        record["id"] = f"qvis_v2_{idx:05d}"
    return selected


def assign_splits(records: list[dict]) -> dict[str, list[dict]]:
    splits = {"train": [], "dev": [], "test": []}
    test_families = {"v2_cross_schema_unsupported", "v2_negated_backend", "v2_negated_runtime", "v2_schema_switch_unsupported"}
    dev_families = {"v2_relationship_supported", "v2_synonym_mitigation"}
    for record in records:
        digest = int(hashlib.sha256((record["id"] + record["query"]).encode("utf-8")).hexdigest()[:8], 16)
        if record["template_family"] in test_families or digest % 100 < 12:
            splits["test"].append(record)
        elif record["template_family"] in dev_families or digest % 100 < 25:
            splits["dev"].append(record)
        else:
            splits["train"].append(record)
    return splits


def summarize(records: list[dict], splits: dict[str, list[dict]], tables: dict[str, list[dict]]) -> dict:
    return {
        "version": "v2",
        "num_records": len(records),
        "tables": {name: len(rows) for name, rows in tables.items()},
        "answerable": sum(r["gold_intent"]["answerable"] for r in records),
        "unsupported": sum(not r["gold_intent"]["answerable"] for r in records),
        "splits": {name: len(rows) for name, rows in splits.items()},
        "split_answerable": {name: sum(r["gold_intent"]["answerable"] for r in rows) for name, rows in splits.items()},
        "split_unsupported": {name: sum(not r["gold_intent"]["answerable"] for r in rows) for name, rows in splits.items()},
        "schema_counts": {name: sum(r["schema"]["table"] == name for r in records) for name in SCHEMA_FIELDS},
        "template_families": sorted({r["template_family"] for r in records}),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--qasm",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data" / "qasm_metrics_v1.csv",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data",
    )
    parser.add_argument("--target-size", type=int, default=2400)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    qasm_rows = load_csv(args.qasm)
    tables = synthetic_tables(qasm_rows)
    for name, rows in tables.items():
        write_csv(args.out_dir / f"quantumvis_v2_{name}.csv", rows)

    records = build_records(tables, args.target_size)
    splits = assign_splits(records)
    write_jsonl(args.out_dir / "quantumvis_intents_v2.jsonl", records)
    for split, rows in splits.items():
        write_jsonl(args.out_dir / f"quantumvis_intents_v2_{split}.jsonl", rows)
    summary = summarize(records, splits, tables)
    summary["outputs"] = {
        "all": str(args.out_dir / "quantumvis_intents_v2.jsonl"),
        **{split: str(args.out_dir / f"quantumvis_intents_v2_{split}.jsonl") for split in splits},
        **{name: str(args.out_dir / f"quantumvis_v2_{name}.csv") for name in tables},
    }
    (args.out_dir / "quantumvis_intents_v2_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
