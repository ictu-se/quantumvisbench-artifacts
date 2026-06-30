#!/usr/bin/env python3
"""Build QuantumVisBench v1 from QASMBench-derived static metrics.

Version 1 improves the feasibility benchmark by adding compiler-aware fields
from raw/transpiled QASM filenames, balanced unsupported requests, and explicit
held-out evaluation splits.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
from pathlib import Path
from statistics import median


SEED = 20260624

METRICS = [
    ("num_qubits", "qubit count"),
    ("num_clbits", "classical bit count"),
    ("operation_count", "operation count"),
    ("measurement_count", "measurement count"),
    ("single_qubit_count", "single-qubit gate count"),
    ("two_qubit_count", "two-qubit gate count"),
    ("multi_qubit_count", "multi-qubit gate count"),
    ("approx_depth", "approximate circuit depth"),
    ("distinct_ops", "number of distinct operation types"),
]

GROUPS = [
    ("algorithm_family", "algorithm family"),
    ("scale", "benchmark scale"),
    ("circuit_variant", "raw or transpiled circuit variant"),
    ("algorithm_prefix", "algorithm prefix"),
]

RELATIONSHIPS = [
    ("num_qubits", "approx_depth", "qubit count", "approximate depth"),
    ("num_qubits", "operation_count", "qubit count", "operation count"),
    ("two_qubit_count", "approx_depth", "two-qubit gate count", "approximate depth"),
    ("operation_count", "approx_depth", "operation count", "approximate depth"),
    ("single_qubit_count", "two_qubit_count", "single-qubit gate count", "two-qubit gate count"),
    ("distinct_ops", "operation_count", "operation diversity", "operation count"),
]

UNSUPPORTED_FIELDS = [
    ("backend error rate", "backend_error_rate", "backend"),
    ("backend calibration date", "calibration_date", "backend"),
    ("hardware topology degree", "hardware_topology_degree", "backend"),
    ("transpilation runtime", "transpilation_time", "qiskit_version"),
    ("SDK version trend", "sdk_version", "sdk_name"),
    ("execution fidelity", "fidelity", "backend"),
    ("error mitigation improvement", "mitigation_gain", "mitigation_method"),
    ("shot-level success probability", "success_probability", "shots"),
    ("queue waiting time", "queue_time", "backend"),
    ("quantum volume of the device", "quantum_volume", "backend"),
]

AMBIGUOUS_UNSUPPORTED = [
    ("Show the best quantum circuits in the benchmark.", "best_circuit", "none"),
    ("Plot quantum advantage for each algorithm family.", "quantum_advantage", "algorithm_family"),
    ("Compare hardware quality across all circuits.", "hardware_quality", "backend"),
    ("Which compiler produced the most reliable circuits?", "compiler_reliability", "compiler"),
]

PARAPHRASES = {
    "compare": [
        "Compare {agg} {label} across {group_label}.",
        "Show how {label} differs by {group_label}.",
        "Create a comparison of {agg} {label} grouped by {group_label}.",
        "For each {group_label}, plot the {agg} {label}.",
    ],
    "rank": [
        "Rank {group_label} by {agg} {label}.",
        "Which {group_label} have the highest {label}?",
        "List the top {group_label} according to {agg} {label}.",
        "Order {group_label} from largest to smallest {label}.",
    ],
    "distribution": [
        "Show the distribution of {label}.",
        "Plot a histogram of {label}.",
        "How is {label} distributed across circuits?",
        "Create a distribution view for {label}.",
    ],
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def stable_float(text: str, low: float, high: float) -> float:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    value = int(digest[:8], 16) / 0xFFFFFFFF
    return low + (high - low) * value


def algorithm_prefix(family: str) -> str:
    cleaned = re.sub(r"_n\d+.*$", "", family)
    cleaned = re.sub(r"_N\d+.*$", "", cleaned)
    return cleaned or family


def load_metrics(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    enhanced = []
    for row in rows:
        item = dict(row)
        for key in [
            "num_qregs",
            "num_cregs",
            "num_qubits",
            "num_clbits",
            "operation_count",
            "measurement_count",
            "single_qubit_count",
            "two_qubit_count",
            "multi_qubit_count",
            "approx_depth",
            "distinct_ops",
        ]:
            item[key] = int(item[key])
        item["circuit_variant"] = "transpiled" if "transpiled" in item["file_name"].lower() else "raw"
        item["base_circuit_id"] = re.sub(r"_transpiled$", "", item["circuit_id"])
        item["algorithm_prefix"] = algorithm_prefix(item["algorithm_family"])
        item["has_measurements"] = item["measurement_count"] > 0
        item["gate_density"] = round(item["operation_count"] / max(item["num_qubits"], 1), 6)
        item["two_qubit_share"] = round(item["two_qubit_count"] / max(item["operation_count"], 1), 6)
        # Deterministic pseudo metadata for charting only, not quantum claims.
        item["estimated_compile_cost"] = round(
            item["operation_count"] * stable_float(item["circuit_id"], 0.0008, 0.0035), 6
        )
        enhanced.append(item)
    return enhanced


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def intent(task: str, chart: str, metric: str, group: str, filt: dict, answerable: bool, reason: str) -> dict:
    return {
        "task_type": task,
        "chart_type": chart,
        "metric": metric,
        "group_by": group,
        "filter": filt,
        "answerable": answerable,
        "reason": reason,
    }


def add(records: list[dict], template_family: str, query: str, gold: dict, fields: list[str], focus_family: str = "") -> None:
    records.append(
        {
            "id": f"qvis_v1_{len(records) + 1:05d}",
            "template_family": template_family,
            "focus_family": focus_family,
            "query": query,
            "schema": {"table": "qasm_metrics_v1", "fields": fields},
            "gold_intent": gold,
        }
    )


def build_records(rows: list[dict], target_size: int) -> list[dict]:
    rng = random.Random(SEED)
    fields = list(rows[0].keys())
    scales = sorted({row["scale"] for row in rows})
    families = sorted({row["algorithm_family"] for row in rows})
    prefixes = sorted({row["algorithm_prefix"] for row in rows})
    metrics = METRICS + [
        ("gate_density", "gate density"),
        ("two_qubit_share", "two-qubit gate share"),
        ("estimated_compile_cost", "estimated compile-cost proxy"),
    ]

    records: list[dict] = []
    aggs = ["median", "mean", "maximum"]

    for metric, label in metrics:
        for group, group_label in GROUPS:
            for template in PARAPHRASES["compare"]:
                agg = rng.choice(aggs)
                add(
                    records,
                    "compare_metric_by_group",
                    template.format(agg=agg, label=label, group_label=group_label),
                    intent("compare", "bar", metric, group, {}, True, "The metric and grouping field are present."),
                    fields,
                )
            for template in PARAPHRASES["rank"]:
                agg = rng.choice(aggs)
                add(
                    records,
                    "rank_group_by_metric",
                    template.format(agg=agg, label=label, group_label=group_label),
                    intent("rank", "bar", metric, group, {}, True, "The metric and grouping field are present."),
                    fields,
                )

        for template in PARAPHRASES["distribution"]:
            add(
                records,
                "distribution_metric",
                template.format(label=label),
                intent("distribution", "histogram", metric, "none", {}, True, "The metric is present."),
                fields,
            )

        for scale in scales:
            add(
                records,
                "scale_filtered_compare",
                f"For {scale} circuits, compare median {label} across algorithm prefixes.",
                intent(
                    "compare",
                    "bar",
                    metric,
                    "algorithm_prefix",
                    {"scale": scale},
                    True,
                    "The scale filter, metric, and algorithm prefix are present.",
                ),
                fields,
            )
            add(
                records,
                "scale_filtered_distribution",
                f"Within {scale} QASMBench circuits, show the distribution of {label}.",
                intent(
                    "distribution",
                    "histogram",
                    metric,
                    "none",
                    {"scale": scale},
                    True,
                    "The scale filter and metric are present.",
                ),
                fields,
            )

        for variant in ["raw", "transpiled"]:
            add(
                records,
                "variant_filtered_rank",
                f"For {variant} circuits, rank algorithm families by {label}.",
                intent(
                    "rank",
                    "bar",
                    metric,
                    "algorithm_family",
                    {"circuit_variant": variant},
                    True,
                    "The circuit variant field identifies raw and transpiled QASM files.",
                ),
                fields,
            )

    for x_metric, y_metric, x_label, y_label in RELATIONSHIPS:
        add(
            records,
            "relationship_metrics",
            f"Plot the relationship between {x_label} and {y_label}.",
            intent(
                "relationship",
                "scatter",
                y_metric,
                "none",
                {"x": x_metric},
                True,
                "Both variables are present in the static QASM metrics.",
            ),
            fields,
        )
        for variant in ["raw", "transpiled"]:
            add(
                records,
                "variant_filtered_relationship",
                f"For {variant} circuits, plot {x_label} against {y_label}.",
                intent(
                    "relationship",
                    "scatter",
                    y_metric,
                    "none",
                    {"x": x_metric, "circuit_variant": variant},
                    True,
                    "Both variables and the circuit variant filter are present.",
                ),
                fields,
            )

    candidate_families = [fam for fam in families if sum(1 for row in rows if row["algorithm_family"] == fam) >= 2]
    for family in candidate_families:
        for metric, label in metrics[:8]:
            add(
                records,
                "family_filtered_distribution",
                f"For {family}, show the distribution of {label}.",
                intent(
                    "distribution",
                    "histogram",
                    metric,
                    "none",
                    {"algorithm_family": family},
                    True,
                    "The algorithm family filter and metric are present.",
                ),
                fields,
                focus_family=family,
            )
            add(
                records,
                "family_variant_compare",
                f"For {family}, compare raw and transpiled {label}.",
                intent(
                    "compare",
                    "bar",
                    metric,
                    "circuit_variant",
                    {"algorithm_family": family},
                    True,
                    "The benchmark contains raw/transpiled variants encoded by filename.",
                ),
                fields,
                focus_family=family,
            )

    for prefix in prefixes[:80]:
        add(
            records,
            "prefix_filtered_complexity",
            f"For {prefix} algorithms, compare approximate circuit depth by raw or transpiled variant.",
            intent(
                "compare",
                "bar",
                "approx_depth",
                "circuit_variant",
                {"algorithm_prefix": prefix},
                True,
                "The algorithm prefix and circuit variant fields are present.",
            ),
            fields,
        )

    for label, metric, group in UNSUPPORTED_FIELDS:
        add(
            records,
            "unsupported_missing_runtime_backend",
            f"Show {label} by {group} for each quantum circuit.",
            intent(
                "unsupported",
                "none",
                metric,
                group,
                {},
                False,
                "The QASM-derived table does not include backend, runtime, hardware, SDK, fidelity, or shot-level execution fields.",
            ),
            fields,
        )
        for scale in scales:
            add(
                records,
                "unsupported_scale_filtered",
                f"For {scale} circuits, plot {label} by {group}.",
                intent(
                    "unsupported",
                    "none",
                    metric,
                    group,
                    {"scale": scale},
                    False,
                    "The scale filter is available, but the requested runtime/backend quantity is absent.",
                ),
                fields,
            )
        for family in rng.sample(families, min(90, len(families))):
            add(
                records,
                "unsupported_family_filtered",
                f"For {family}, compare {label} across circuits.",
                intent(
                    "unsupported",
                    "none",
                    metric,
                    group,
                    {"algorithm_family": family},
                    False,
                    "The family filter is available, but the requested runtime/backend quantity is absent.",
                ),
                fields,
                focus_family=family,
            )
        for variant in ["raw", "transpiled"]:
            add(
                records,
                "unsupported_variant_filtered",
                f"For {variant} circuits, compare {label} across {group}.",
                intent(
                    "unsupported",
                    "none",
                    metric,
                    group,
                    {"circuit_variant": variant},
                    False,
                    "The circuit variant is available, but the requested runtime/backend quantity is absent.",
                ),
                fields,
            )

    for query, metric, group in AMBIGUOUS_UNSUPPORTED:
        add(
            records,
            "unsupported_ambiguous_qse",
            query,
            intent(
                "unsupported",
                "none",
                metric,
                group,
                {},
                False,
                "The request lacks an observable metric or asks for a claim not supported by static QASM metrics.",
            ),
            fields,
        )

    # Add controlled paraphrase duplicates until the target size is reached.
    base_answerable = [r for r in records if r["gold_intent"]["answerable"]]
    idx = 0
    while len(records) < target_size and idx < target_size * 3:
        source = base_answerable[idx % len(base_answerable)]
        gold = dict(source["gold_intent"])
        query = source["query"]
        prefix = rng.choice(["Could you", "Please", "I need to", "For the report,"])
        if prefix == "I need to":
            new_query = f"I need to {query[0].lower()}{query[1:]}"
        else:
            new_query = f"{prefix} {query[0].lower()}{query[1:]}"
        add(records, source["template_family"] + "_paraphrase", new_query, gold, fields, source.get("focus_family", ""))
        idx += 1

    return balanced_sample(records, target_size)


def balanced_sample(records: list[dict], target_size: int) -> list[dict]:
    rng = random.Random(SEED + 17)
    unsupported = [record for record in records if not record["gold_intent"]["answerable"]]
    answerable = [record for record in records if record["gold_intent"]["answerable"]]

    target_unsupported = min(len(unsupported), max(1, round(target_size * 0.30)))
    target_answerable = min(len(answerable), target_size - target_unsupported)
    if target_answerable + target_unsupported < target_size:
        needed = target_size - target_answerable - target_unsupported
        target_answerable += min(len(answerable) - target_answerable, needed)

    selected = rng.sample(answerable, target_answerable) + rng.sample(unsupported, target_unsupported)
    rng.shuffle(selected)
    rekeyed = []
    for idx, record in enumerate(selected, start=1):
        item = dict(record)
        item["id"] = f"qvis_v1_{idx:05d}"
        rekeyed.append(item)
    return rekeyed


def assign_splits(records: list[dict]) -> dict[str, list[dict]]:
    template_holdout = {
        "variant_filtered_relationship",
        "unsupported_scale_filtered",
        "unsupported_ambiguous_qse",
    }
    families = sorted({r["focus_family"] for r in records if r.get("focus_family")})
    family_holdout = set(families[::7])
    splits = {"train": [], "dev": [], "test": []}

    for record in records:
        key = record["id"] + record["query"]
        bucket = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 100
        if record["template_family"] in template_holdout or record.get("focus_family") in family_holdout:
            splits["test"].append(record)
        elif bucket < 15:
            splits["dev"].append(record)
        else:
            splits["train"].append(record)
    return splits


def write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=True) + "\n")


def summarize(records: list[dict], splits: dict[str, list[dict]], rows: list[dict]) -> dict:
    return {
        "version": "v1",
        "num_metric_rows": len(rows),
        "num_records": len(records),
        "answerable": sum(r["gold_intent"]["answerable"] for r in records),
        "unsupported": sum(not r["gold_intent"]["answerable"] for r in records),
        "splits": {name: len(items) for name, items in splits.items()},
        "split_answerable": {
            name: sum(r["gold_intent"]["answerable"] for r in items) for name, items in splits.items()
        },
        "split_unsupported": {
            name: sum(not r["gold_intent"]["answerable"] for r in items) for name, items in splits.items()
        },
        "template_families": sorted({r["template_family"] for r in records}),
        "metric_profile": {
            "families": len({row["algorithm_family"] for row in rows}),
            "algorithm_prefixes": len({row["algorithm_prefix"] for row in rows}),
            "raw_rows": sum(row["circuit_variant"] == "raw" for row in rows),
            "transpiled_rows": sum(row["circuit_variant"] == "transpiled" for row in rows),
            "max_qubits": max(row["num_qubits"] for row in rows),
            "median_depth": median(row["approx_depth"] for row in rows),
            "max_depth": max(row["approx_depth"] for row in rows),
        },
    }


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
    parser.add_argument("--target-size", type=int, default=1800)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_metrics(args.metrics)
    metrics_v1 = args.out_dir / "qasm_metrics_v1.csv"
    write_csv(metrics_v1, rows)

    records = build_records(rows, args.target_size)
    splits = assign_splits(records)
    all_path = args.out_dir / "quantumvis_intents_v1.jsonl"
    write_jsonl(all_path, records)
    for name, items in splits.items():
        write_jsonl(args.out_dir / f"quantumvis_intents_v1_{name}.jsonl", items)

    summary = summarize(records, splits, rows)
    summary["outputs"] = {
        "metrics_v1": str(metrics_v1),
        "all": str(all_path),
        **{name: str(args.out_dir / f"quantumvis_intents_v1_{name}.jsonl") for name in splits},
    }
    summary_path = args.out_dir / "quantumvis_intents_v1_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
