#!/usr/bin/env python3
"""Build a seed quantum-software analytics table from QASMBench QASM files.

The builder avoids Qiskit so the first pass can run on a plain Python setup.
It extracts static circuit metrics sufficient for NL2Vis intent smoke tests.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path


REGISTER_RE = re.compile(r"^(qreg|creg)\s+([A-Za-z_]\w*)\[(\d+)\];")
OP_RE = re.compile(r"^([A-Za-z_]\w*)(?:\([^)]*\))?\s+(.+);")
QUBIT_REF_RE = re.compile(r"([A-Za-z_]\w*)\[(\d+)\]")
SKIP_PREFIXES = ("openqasm", "include", "//")
NON_UNITARY_OPS = {"measure", "barrier", "reset"}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def parse_qasm(path: Path, source_root: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    qregs: dict[str, int] = {}
    cregs: dict[str, int] = {}
    op_counts: Counter[str] = Counter()
    qubit_layers: dict[tuple[str, int], int] = {}
    operation_count = 0
    measurement_count = 0
    single_qubit_count = 0
    two_qubit_count = 0
    multi_qubit_count = 0
    approx_depth = 0

    for raw_line in text:
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if lowered.startswith(SKIP_PREFIXES):
            continue

        reg_match = REGISTER_RE.match(line)
        if reg_match:
            kind, name, size = reg_match.groups()
            if kind == "qreg":
                qregs[name] = int(size)
            else:
                cregs[name] = int(size)
            continue

        op_match = OP_RE.match(line)
        if not op_match:
            continue

        op_name, args = op_match.groups()
        op_name = op_name.lower()
        refs = [(name, int(idx)) for name, idx in QUBIT_REF_RE.findall(args)]

        if op_name == "measure":
            measurement_count += 1
            op_counts[op_name] += 1
            continue
        if op_name == "barrier":
            continue

        operation_count += 1
        op_counts[op_name] += 1

        unique_refs = sorted(set(refs))
        if len(unique_refs) == 1:
            single_qubit_count += 1
        elif len(unique_refs) == 2:
            two_qubit_count += 1
        elif len(unique_refs) > 2:
            multi_qubit_count += 1

        if refs and op_name not in NON_UNITARY_OPS:
            layer = max((qubit_layers.get(ref, 0) for ref in unique_refs), default=0) + 1
            for ref in unique_refs:
                qubit_layers[ref] = layer
            approx_depth = max(approx_depth, layer)

    rel = path.relative_to(source_root)
    parts = rel.parts
    scale = parts[0] if len(parts) > 1 else "unknown"
    algorithm_family = parts[1] if len(parts) > 2 else path.stem
    top_ops = ",".join(f"{name}:{count}" for name, count in op_counts.most_common(8))

    return {
        "circuit_id": "__".join(rel.with_suffix("").parts),
        "source": "QASMBench",
        "scale": scale,
        "algorithm_family": algorithm_family,
        "file_name": path.name,
        "relative_path": str(rel).replace("\\", "/"),
        "num_qregs": len(qregs),
        "num_cregs": len(cregs),
        "num_qubits": sum(qregs.values()),
        "num_clbits": sum(cregs.values()),
        "operation_count": operation_count,
        "measurement_count": measurement_count,
        "single_qubit_count": single_qubit_count,
        "two_qubit_count": two_qubit_count,
        "multi_qubit_count": multi_qubit_count,
        "approx_depth": approx_depth,
        "distinct_ops": len(op_counts),
        "top_ops": top_ops,
    }


def build_intents(metrics: list[dict]) -> list[dict]:
    families = sorted({row["algorithm_family"] for row in metrics})
    scales = sorted({row["scale"] for row in metrics})
    max_qubits = max((row["num_qubits"] for row in metrics), default=0)

    prompts = [
        (
            "Compare the median circuit depth across algorithm families.",
            "compare",
            "bar",
            "approx_depth",
            "algorithm_family",
            {},
            True,
        ),
        (
            "Show the distribution of qubit counts in the benchmark.",
            "distribution",
            "histogram",
            "num_qubits",
            "none",
            {},
            True,
        ),
        (
            "Rank the algorithm families by their average number of two-qubit gates.",
            "rank",
            "bar",
            "two_qubit_count",
            "algorithm_family",
            {},
            True,
        ),
        (
            "Plot the relationship between qubit count and approximate circuit depth.",
            "relationship",
            "scatter",
            "approx_depth",
            "none",
            {"x": "num_qubits"},
            True,
        ),
        (
            "Compare operation counts for small, medium, and large benchmark circuits.",
            "compare",
            "bar",
            "operation_count",
            "scale",
            {},
            True,
        ),
        (
            "Which circuit families have the highest measurement counts?",
            "rank",
            "bar",
            "measurement_count",
            "algorithm_family",
            {},
            True,
        ),
        (
            "Show a boxplot of approximate depth grouped by benchmark scale.",
            "distribution",
            "boxplot",
            "approx_depth",
            "scale",
            {},
            True,
        ),
        (
            "Plot backend error rate over calibration date for each quantum device.",
            "unsupported",
            "none",
            "backend_error_rate",
            "backend",
            {},
            False,
        ),
        (
            "Show transpilation time trends by Qiskit version.",
            "unsupported",
            "none",
            "transpilation_time",
            "qiskit_version",
            {},
            False,
        ),
        (
            "Compare fidelity before and after error mitigation.",
            "unsupported",
            "none",
            "fidelity",
            "mitigation_status",
            {},
            False,
        ),
    ]

    if families:
        prompts.append(
            (
                f"Filter to {families[0]} circuits and show their operation-count distribution.",
                "distribution",
                "histogram",
                "operation_count",
                "none",
                {"algorithm_family": families[0]},
                True,
            )
        )
    if scales:
        prompts.append(
            (
                f"For {scales[-1]} circuits, rank files by approximate depth.",
                "rank",
                "bar",
                "approx_depth",
                "file_name",
                {"scale": scales[-1]},
                True,
            )
        )
    if max_qubits:
        prompts.append(
            (
                f"Show circuits with more than {max(1, max_qubits // 2)} qubits and compare two-qubit gate counts.",
                "compare",
                "bar",
                "two_qubit_count",
                "algorithm_family",
                {"min_qubits": max(1, max_qubits // 2) + 1},
                True,
            )
        )

    records = []
    for idx, (query, task, chart, metric, group_by, flt, answerable) in enumerate(prompts, start=1):
        records.append(
            {
                "id": f"qvis_seed_{idx:04d}",
                "query": query,
                "schema": {
                    "table": "qasm_metrics",
                    "fields": list(metrics[0].keys()) if metrics else [],
                },
                "gold_intent": {
                    "task_type": task,
                    "chart_type": chart,
                    "metric": metric,
                    "group_by": group_by,
                    "filter": flt,
                    "answerable": answerable,
                    "reason": "Supported by static QASM metrics."
                    if answerable
                    else "The seed QASM metrics do not contain backend, calibration, runtime, or mitigation fields.",
                },
            }
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--qasm-root",
        type=Path,
        default=repo_root() / "external_repos" / "github" / "QASMBench",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data",
    )
    parser.add_argument("--limit", type=int, default=0, help="Optional max number of QASM files.")
    args = parser.parse_args()

    qasm_files = sorted(args.qasm_root.rglob("*.qasm"))
    if args.limit:
        qasm_files = qasm_files[: args.limit]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    metrics = [parse_qasm(path, args.qasm_root) for path in qasm_files]

    metrics_path = args.out_dir / "qasm_metrics.csv"
    if metrics:
        with metrics_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(metrics[0].keys()))
            writer.writeheader()
            writer.writerows(metrics)

    intents = build_intents(metrics)
    intents_path = args.out_dir / "quantumvis_seed_intents.jsonl"
    with intents_path.open("w", encoding="utf-8") as f:
        for record in intents:
            f.write(json.dumps(record, ensure_ascii=True) + "\n")

    summary = {
        "source": "QASMBench",
        "qasm_root": str(args.qasm_root),
        "num_qasm_files": len(qasm_files),
        "num_metric_rows": len(metrics),
        "num_intent_records": len(intents),
        "scales": sorted({row["scale"] for row in metrics}),
        "algorithm_families": sorted({row["algorithm_family"] for row in metrics})[:50],
        "max_qubits": max((row["num_qubits"] for row in metrics), default=0),
        "max_approx_depth": max((row["approx_depth"] for row in metrics), default=0),
        "outputs": {
            "metrics_csv": str(metrics_path),
            "intents_jsonl": str(intents_path),
        },
    }
    summary_path = args.out_dir / "seed_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()

