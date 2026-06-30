#!/usr/bin/env python3
"""Expand the seed QuantumVisBench intent set from parsed QASM metrics."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


METRICS = [
    ("num_qubits", "qubit count"),
    ("operation_count", "operation count"),
    ("measurement_count", "measurement count"),
    ("single_qubit_count", "single-qubit gate count"),
    ("two_qubit_count", "two-qubit gate count"),
    ("multi_qubit_count", "multi-qubit gate count"),
    ("approx_depth", "approximate circuit depth"),
    ("distinct_ops", "number of distinct operation types"),
]

UNSUPPORTED = [
    ("backend error rate", "backend_error_rate", "backend"),
    ("calibration date trend", "calibration_date", "backend"),
    ("transpilation runtime", "transpilation_time", "qiskit_version"),
    ("execution fidelity", "fidelity", "backend"),
    ("error mitigation gain", "mitigation_gain", "mitigation_status"),
    ("hardware queue time", "queue_time", "backend"),
    ("shot-level success probability", "success_probability", "shots"),
]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def read_metrics(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def add_record(records: list[dict], template_family: str, query: str, intent: dict, schema_fields: list[str]) -> None:
    records.append(
        {
            "id": f"qvis_v0_{len(records) + 1:05d}",
            "template_family": template_family,
            "query": query,
            "schema": {"table": "qasm_metrics", "fields": schema_fields},
            "gold_intent": intent,
        }
    )


def build_records(rows: list[dict]) -> list[dict]:
    schema_fields = list(rows[0].keys())
    families = sorted({row["algorithm_family"] for row in rows})
    scales = sorted({row["scale"] for row in rows})
    records: list[dict] = []

    for metric, label in METRICS:
        add_record(
            records,
            "compare_family_metric",
            f"Compare median {label} across algorithm families.",
            {
                "task_type": "compare",
                "chart_type": "bar",
                "metric": metric,
                "group_by": "algorithm_family",
                "filter": {},
                "answerable": True,
                "reason": "Supported by static QASM metrics.",
            },
            schema_fields,
        )
        add_record(
            records,
            "distribution_metric",
            f"Show the distribution of {label} across all QASMBench circuits.",
            {
                "task_type": "distribution",
                "chart_type": "histogram",
                "metric": metric,
                "group_by": "none",
                "filter": {},
                "answerable": True,
                "reason": "Supported by static QASM metrics.",
            },
            schema_fields,
        )
        add_record(
            records,
            "rank_family_metric",
            f"Rank algorithm families by average {label}.",
            {
                "task_type": "rank",
                "chart_type": "bar",
                "metric": metric,
                "group_by": "algorithm_family",
                "filter": {},
                "answerable": True,
                "reason": "Supported by static QASM metrics.",
            },
            schema_fields,
        )
        for scale in scales:
            add_record(
                records,
                "scale_filtered_rank",
                f"For {scale} circuits, rank algorithm families by {label}.",
                {
                    "task_type": "rank",
                    "chart_type": "bar",
                    "metric": metric,
                    "group_by": "algorithm_family",
                    "filter": {"scale": scale},
                    "answerable": True,
                    "reason": "Supported by static QASM metrics and scale metadata.",
                },
                schema_fields,
            )
            add_record(
                records,
                "scale_filtered_distribution",
                f"Within the {scale} benchmark group, show the distribution of {label}.",
                {
                    "task_type": "distribution",
                    "chart_type": "histogram",
                    "metric": metric,
                    "group_by": "none",
                    "filter": {"scale": scale},
                    "answerable": True,
                    "reason": "Supported by static QASM metrics and scale metadata.",
                },
                schema_fields,
            )

    relationships = [
        ("num_qubits", "approx_depth", "qubit count", "approximate depth"),
        ("num_qubits", "operation_count", "qubit count", "operation count"),
        ("two_qubit_count", "approx_depth", "two-qubit gate count", "approximate depth"),
        ("operation_count", "approx_depth", "operation count", "approximate depth"),
        ("single_qubit_count", "two_qubit_count", "single-qubit gate count", "two-qubit gate count"),
    ]
    for x_metric, y_metric, x_label, y_label in relationships:
        add_record(
            records,
            "relationship_metrics",
            f"Plot the relationship between {x_label} and {y_label}.",
            {
                "task_type": "relationship",
                "chart_type": "scatter",
                "metric": y_metric,
                "group_by": "none",
                "filter": {"x": x_metric},
                "answerable": True,
                "reason": "Both variables are present in the static QASM metrics.",
            },
            schema_fields,
        )

    for family in families[:60]:
        for metric, label in METRICS[:5]:
            add_record(
                records,
                "family_filtered_distribution",
                f"For {family}, show the distribution of {label}.",
                {
                    "task_type": "distribution",
                    "chart_type": "histogram",
                    "metric": metric,
                    "group_by": "none",
                    "filter": {"algorithm_family": family},
                    "answerable": True,
                    "reason": "Supported by static QASM metrics and algorithm-family metadata.",
                },
                schema_fields,
            )

    for item_label, metric, group_by in UNSUPPORTED:
        add_record(
            records,
            "unsupported_missing_backend_runtime",
            f"Show {item_label} by {group_by} for each quantum circuit.",
            {
                "task_type": "unsupported",
                "chart_type": "none",
                "metric": metric,
                "group_by": group_by,
                "filter": {},
                "answerable": False,
                "reason": "The QASM-derived table does not include backend, calibration, runtime, fidelity, mitigation, hardware, or shot-level fields.",
            },
            schema_fields,
        )
        for scale in scales:
            add_record(
                records,
                "unsupported_with_scale_filter",
                f"For {scale} circuits, plot {item_label} by {group_by}.",
                {
                    "task_type": "unsupported",
                    "chart_type": "none",
                    "metric": metric,
                    "group_by": group_by,
                    "filter": {"scale": scale},
                    "answerable": False,
                    "reason": "Scale is available, but the requested quantum runtime/backend quantity is absent from the QASM-derived table.",
                },
                schema_fields,
            )

    return records


def split_records(records: list[dict]) -> dict[str, list[dict]]:
    test_families = {"relationship_metrics", "unsupported_with_scale_filter"}
    dev_families = {"scale_filtered_distribution", "family_filtered_distribution"}
    splits = {"train": [], "dev": [], "test": []}
    for record in records:
        family = record["template_family"]
        if family in test_families:
            splits["test"].append(record)
        elif family in dev_families:
            splits["dev"].append(record)
        else:
            splits["train"].append(record)
    return splits


def write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--metrics",
        type=Path,
        default=repo_root()
        / "manuscripts"
        / "10_quantumvisbench_qse_nl2vis"
        / "data"
        / "qasm_metrics.csv",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data",
    )
    args = parser.parse_args()

    rows = read_metrics(args.metrics)
    records = build_records(rows)
    splits = split_records(records)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    all_path = args.out_dir / "quantumvis_intents_v0.jsonl"
    write_jsonl(all_path, records)
    for split, split_records_ in splits.items():
        write_jsonl(args.out_dir / f"quantumvis_intents_v0_{split}.jsonl", split_records_)

    summary = {
        "num_records": len(records),
        "splits": {split: len(items) for split, items in splits.items()},
        "template_families": sorted({record["template_family"] for record in records}),
        "answerable": sum(record["gold_intent"]["answerable"] for record in records),
        "unsupported": sum(not record["gold_intent"]["answerable"] for record in records),
        "outputs": {
            "all": str(all_path),
            **{split: str(args.out_dir / f"quantumvis_intents_v0_{split}.jsonl") for split in splits},
        },
    }
    summary_path = args.out_dir / "quantumvis_intents_v0_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()

