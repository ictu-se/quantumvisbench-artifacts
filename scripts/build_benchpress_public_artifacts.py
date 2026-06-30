#!/usr/bin/env python3
"""Build public Benchpress-derived QSE analytics artifacts.

This script parses the Benchpress ``previous_results`` JSON files and produces
an executable table plus a small NL2Vis intent split over real measured
benchmark logs. The goal is not to replace QuantumVisBench v2, whose synthetic
tables provide controlled schema stress tests, but to add a public measured
QSE artifact layer that can support claims about compiler/transpilation
analytics.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path


SEED = 20260624 + 30

FIELDS = [
    "result_id",
    "source_file",
    "sdk",
    "sdk_version",
    "benchpress_version",
    "run_datetime",
    "benchmark_group",
    "benchmark_name",
    "benchmark_fullname",
    "benchmark_param",
    "topology",
    "benchmark_family",
    "input_num_qubits",
    "output_num_qubits",
    "output_circuit_operations",
    "output_gate_count_2q",
    "output_depth_2q",
    "mean_time_s",
    "median_time_s",
    "min_time_s",
    "max_time_s",
    "stddev_time_s",
    "rounds",
]

SCHEMA = {
    "table": "benchpress_public_transpile_results",
    "fields": FIELDS,
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")


def infer_sdk(path: Path, data: dict) -> tuple[str, str]:
    parts = [part.lower() for part in path.parts]
    if "qiskit" in parts:
        info = data.get("qiskit_info") or {}
        return "qiskit", str(info.get("qiskit") or version_from_name(path.name))
    if "qpanda" in parts:
        return "qpanda", version_from_name(path.name)
    if "tket" in parts:
        match = re.search(r"tket[\\/](\d+\.\d+\.\d+)", str(path).replace("\\", "/"))
        return "tket", match.group(1) if match else version_from_name(path.name)
    return "unknown", version_from_name(path.name)


def version_from_name(name: str) -> str:
    match = re.search(r"(\d+\.\d+(?:\.\d+)?(?:rc\d+)?)", name)
    return match.group(1) if match else "unknown"


def topology_from_benchmark(benchmark: dict, source_file: Path) -> str:
    params = benchmark.get("params") or {}
    circ_and_topo = params.get("circ_and_topo")
    if isinstance(circ_and_topo, list) and len(circ_and_topo) >= 2:
        return str(circ_and_topo[1])
    name = source_file.stem.lower()
    for topo in ["all-to-all", "heavy-hex", "linear", "square", "device"]:
        if topo in name:
            return topo
    return "unspecified"


def family_from_benchmark(benchmark: dict) -> str:
    extra = benchmark.get("extra_info") or {}
    for key in ["ham_category", "ham_primary_type", "benchmark_family", "algorithm_family"]:
        if key in extra and extra[key] not in (None, ""):
            return str(extra[key])
    param = str(benchmark.get("param") or benchmark.get("name") or "")
    token = re.split(r"[_\-\[]", param, maxsplit=1)[0]
    return token or "unknown"


def parse_rows(results_root: Path) -> list[dict]:
    rows: list[dict] = []
    for path in sorted(results_root.rglob("*.json")):
        data = read_json(path)
        sdk, sdk_version = infer_sdk(path, data)
        rel = path.relative_to(results_root).as_posix()
        for benchmark in data.get("benchmarks", []):
            group = str(benchmark.get("group") or "")
            if "Transpile" not in group:
                continue
            stats = benchmark.get("stats") or {}
            extra = benchmark.get("extra_info") or {}
            rows.append(
                {
                    "result_id": f"bp_{len(rows) + 1:05d}",
                    "source_file": rel,
                    "sdk": sdk,
                    "sdk_version": sdk_version,
                    "benchpress_version": str(data.get("version") or ""),
                    "run_datetime": str(data.get("datetime") or ""),
                    "benchmark_group": group,
                    "benchmark_name": str(benchmark.get("name") or ""),
                    "benchmark_fullname": str(benchmark.get("fullname") or ""),
                    "benchmark_param": str(benchmark.get("param") or ""),
                    "topology": topology_from_benchmark(benchmark, path),
                    "benchmark_family": family_from_benchmark(benchmark),
                    "input_num_qubits": extra.get("input_num_qubits", ""),
                    "output_num_qubits": extra.get("output_num_qubits", ""),
                    "output_circuit_operations": json.dumps(extra.get("output_circuit_operations", {}), sort_keys=True),
                    "output_gate_count_2q": extra.get("output_gate_count_2q", ""),
                    "output_depth_2q": extra.get("output_depth_2q", ""),
                    "mean_time_s": stats.get("mean", ""),
                    "median_time_s": stats.get("median", ""),
                    "min_time_s": stats.get("min", ""),
                    "max_time_s": stats.get("max", ""),
                    "stddev_time_s": stats.get("stddev", ""),
                    "rounds": stats.get("rounds", ""),
                }
            )
    return rows


def intent(task: str, chart: str, metric: str | None, group_by: str, filt: dict, answerable: bool, reason: str) -> dict:
    return {
        "task_type": task,
        "chart_type": chart,
        "metric": metric,
        "group_by": group_by,
        "filter": filt,
        "answerable": answerable,
        "reason": reason,
    }


def make_record(idx: int, template: str, query: str, gold: dict) -> dict:
    return {
        "id": f"qvis_bp_{idx:05d}",
        "source": "benchpress_previous_results",
        "template_family": template,
        "query": query,
        "schema": SCHEMA,
        "gold": gold,
        "gold_intent": gold,
    }


def build_intents(rows: list[dict], count: int) -> list[dict]:
    rng = random.Random(SEED)
    sdks = sorted({r["sdk"] for r in rows if r["sdk"]})
    versions = sorted({r["sdk_version"] for r in rows if r["sdk_version"] and r["sdk_version"] != "unknown"})
    topologies = sorted({r["topology"] for r in rows if r["topology"] and r["topology"] != "unspecified"})
    families = sorted({r["benchmark_family"] for r in rows if r["benchmark_family"] and r["benchmark_family"] != "unknown"})

    records: list[dict] = []
    templates = [
        lambda: (
            "bp_compare_runtime_by_sdk",
            "Compare mean transpilation runtime by SDK.",
            intent("compare", "bar", "mean_time_s", "sdk", {}, True, "Benchpress timing and SDK fields are present."),
        ),
        lambda: (
            "bp_compare_runtime_by_version",
            "Compare median transpilation runtime by SDK version.",
            intent("compare", "bar", "median_time_s", "sdk_version", {}, True, "Benchpress timing and SDK-version fields are present."),
        ),
        lambda: (
            "bp_rank_topology_depth",
            "Rank hardware topologies by two-qubit output depth.",
            intent("rank", "bar", "output_depth_2q", "topology", {}, True, "Topology and output-depth fields are present."),
        ),
        lambda: (
            "bp_relationship_size_runtime",
            "Show the relationship between input qubit count and mean transpilation runtime.",
            intent("relationship", "scatter", "mean_time_s", "", {"x": "input_num_qubits"}, True, "Input size and mean runtime fields are present."),
        ),
        lambda: (
            "bp_distribution_twoq",
            "Show the distribution of output two-qubit gate counts.",
            intent("distribution", "histogram", "output_gate_count_2q", "", {}, True, "Output two-qubit gate count is present."),
        ),
    ]

    idx = 1
    while len(records) < count:
        template, query, gold = rng.choice(templates)()
        if rng.random() < 0.35 and sdks and gold["answerable"]:
            sdk = rng.choice(sdks)
            query = f"For {sdk}, {query[0].lower() + query[1:]}"
            gold = {**gold, "filter": {**gold["filter"], "sdk": sdk}}
            template += "_sdk_filter"
        if rng.random() < 0.25 and topologies and gold["answerable"]:
            topology = rng.choice(topologies)
            query = f"On {topology} topology, {query[0].lower() + query[1:]}"
            gold = {**gold, "filter": {**gold["filter"], "topology": topology}}
            template += "_topology_filter"
        if rng.random() < 0.20 and families and gold["answerable"]:
            family = rng.choice(families)
            query = f"For {family} benchmarks, {query[0].lower() + query[1:]}"
            gold = {**gold, "filter": {**gold["filter"], "benchmark_family": family}}
            template += "_family_filter"
        records.append(make_record(idx, template, query, gold))
        idx += 1

    unsupported = [
        (
            "bp_unsupported_backend_calibration",
            "Plot backend calibration error rate by calibration date.",
            intent("unsupported", "none", "backend_error_rate", "calibration_date", {}, False, "Benchpress result logs do not contain backend calibration fields."),
        ),
        (
            "bp_unsupported_execution_fidelity",
            "Compare execution fidelity by backend.",
            intent("unsupported", "none", "fidelity", "backend", {}, False, "Benchpress transpilation logs do not contain execution fidelity fields."),
        ),
        (
            "bp_unsupported_queue",
            "Show queue waiting time by SDK.",
            intent("unsupported", "none", "queue_time_min", "sdk", {}, False, "Benchpress timing logs contain benchmark runtime, not backend queue waiting time."),
        ),
    ]
    for template, query, gold in unsupported:
        for _ in range(max(1, count // 10)):
            records.append(make_record(idx, template, query, gold))
            idx += 1

    rng.shuffle(records)
    for i, record in enumerate(records, 1):
        record["id"] = f"qvis_bp_{i:05d}"
    return records


def split_records(records: list[dict]) -> dict[str, list[dict]]:
    train: list[dict] = []
    dev: list[dict] = []
    test: list[dict] = []
    for idx, record in enumerate(records):
        if idx % 10 == 0:
            test.append(record)
        elif idx % 10 == 1:
            dev.append(record)
        else:
            train.append(record)
    return {"train": train, "dev": dev, "test": test}


def summarize(rows: list[dict], records: list[dict], splits: dict[str, list[dict]], source_root: Path) -> dict:
    def nonempty(field: str) -> int:
        return sum(1 for row in rows if row.get(field) not in ("", None))

    return {
        "version": "benchpress_public",
        "source": "Qiskit/benchpress previous_results branch",
        "source_root": str(source_root),
        "transpile_rows": len(rows),
        "source_files": len({r["source_file"] for r in rows}),
        "sdk_versions": sorted({f"{r['sdk']} {r['sdk_version']}" for r in rows}),
        "benchmark_groups": sorted({r["benchmark_group"] for r in rows}),
        "topologies": sorted({r["topology"] for r in rows}),
        "nonempty": {
            "input_num_qubits": nonempty("input_num_qubits"),
            "output_depth_2q": nonempty("output_depth_2q"),
            "output_gate_count_2q": nonempty("output_gate_count_2q"),
            "mean_time_s": nonempty("mean_time_s"),
        },
        "intent_records": len(records),
        "split_counts": {split: len(items) for split, items in splits.items()},
        "answerable": sum(1 for r in records if r["gold"]["answerable"]),
        "unsupported": sum(1 for r in records if not r["gold"]["answerable"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source-root",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "external_sources" / "benchpress_previous_results",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data",
    )
    parser.add_argument("--intent-count", type=int, default=420)
    args = parser.parse_args()

    rows = parse_rows(args.source_root)
    records = build_intents(rows, args.intent_count)
    splits = split_records(records)

    write_csv(args.out_dir / "benchpress_public_transpile_results.csv", rows)
    write_jsonl(args.out_dir / "quantumvis_intents_benchpress_public.jsonl", records)
    for split, items in splits.items():
        write_jsonl(args.out_dir / f"quantumvis_intents_benchpress_public_{split}.jsonl", items)

    summary = summarize(rows, records, splits, args.source_root)
    (args.out_dir / "benchpress_public_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
