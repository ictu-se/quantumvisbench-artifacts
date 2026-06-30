#!/usr/bin/env python3
"""Build an independent adversarial challenge split for QuantumVisBench.

The challenge split is non-human but intentionally not generated from the same
simple v1/v2 templates. It stresses paraphrases, keyword traps, negation,
schema switching, ambiguous/multi-intent requests, and measured Benchpress
compiler-log analytics.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path


SEED = 20260624 + 40


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")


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


def record(idx: int, source: str, template: str, schema: dict, query: str, gold: dict) -> dict:
    return {
        "id": f"qvis_ch_{idx:05d}",
        "source": source,
        "template_family": template,
        "query": query,
        "schema": schema,
        "gold": gold,
        "gold_intent": gold,
    }


def schema(table: str, rows: list[dict]) -> dict:
    return {"table": table, "fields": list(rows[0].keys())}


def build(data_dir: Path, count_per_family: int) -> list[dict]:
    rng = random.Random(SEED)
    qasm = load_csv(data_dir / "quantumvis_v2_qasm_static.csv")
    transpile = load_csv(data_dir / "quantumvis_v2_transpilation_runs.csv")
    calibration = load_csv(data_dir / "quantumvis_v2_backend_calibrations.csv")
    execution = load_csv(data_dir / "quantumvis_v2_execution_trials.csv")
    benchpress = load_csv(data_dir / "benchpress_public_transpile_results.csv")

    schemas = {
        "qasm_static": schema("qasm_static", qasm),
        "transpilation_runs": schema("transpilation_runs", transpile),
        "backend_calibrations": schema("backend_calibrations", calibration),
        "execution_trials": schema("execution_trials", execution),
        "benchpress_public_transpile_results": schema("benchpress_public_transpile_results", benchpress),
    }
    families = sorted({row["algorithm_family"] for row in qasm})
    backends = sorted({row["backend"] for row in calibration})
    compilers = sorted({row["compiler"] for row in transpile})
    sdk_values = sorted({row["sdk"] for row in benchpress})
    topologies = sorted({row["topology"] for row in benchpress if row["topology"] != "unspecified"})
    bp_families = sorted({row["benchmark_family"] for row in benchpress if row["benchmark_family"] != "unknown"})

    specs: list[tuple[str, str, dict, str, dict]] = []

    for _ in range(count_per_family):
        family = rng.choice(families)
        specs.append(
            (
                "qasm_static",
                "challenge_synonym_reliability_static_unsupported",
                schemas["qasm_static"],
                f"Which devices look most reliable for {family} circuits?",
                intent("unsupported", "none", "median_error_rate", "backend", {"algorithm_family": family}, False, "Device reliability requires backend calibration fields, absent from qasm_static."),
            )
        )
        specs.append(
            (
                "backend_calibrations",
                "challenge_synonym_reliability_calibration",
                schemas["backend_calibrations"],
                "Which devices look most reliable right now?",
                intent("rank", "bar", "median_error_rate", "backend", {}, True, "Reliability maps to lower backend error rate in the calibration schema."),
            )
        )
        specs.append(
            (
                "execution_trials",
                "challenge_synonym_best_execution",
                schemas["execution_trials"],
                f"For {family}, which backend seems to give the cleanest runs?",
                intent("rank", "bar", "fidelity", "backend", {"algorithm_family": family}, True, "Cleanest runs maps to execution fidelity by backend."),
            )
        )
        specs.append(
            (
                "transpilation_runs",
                "challenge_keyword_trap_runtime_negated",
                schemas["transpilation_runs"],
                "Do not plot runtime; I want the post-compile depth by compiler.",
                intent("compare", "bar", "final_depth", "compiler", {}, True, "The negated runtime phrase is not the plotted intent."),
            )
        )
        compiler = rng.choice(compilers)
        specs.append(
            (
                "transpilation_runs",
                "challenge_compiler_filter_synonym",
                schemas["transpilation_runs"],
                f"When using {compiler}, how much routing bloat do circuits get across optimization levels?",
                intent("compare", "bar", "routing_overhead", "optimization_level", {"compiler": compiler}, True, "Routing bloat maps to routing_overhead with a compiler filter."),
            )
        )
        backend = rng.choice(backends)
        specs.append(
            (
                "execution_trials",
                "challenge_ambiguous_multi_intent",
                schemas["execution_trials"],
                f"For {backend}, show both execution time by mitigation and fidelity by scale.",
                intent("unsupported", "none", None, "none", {"backend": backend}, False, "The current single-intent schema cannot represent two requested charts at once."),
            )
        )
        specs.append(
            (
                "backend_calibrations",
                "challenge_schema_switch_unsupported",
                schemas["backend_calibrations"],
                "Using calibration data, compare transpilation runtime by SDK version.",
                intent("unsupported", "none", "transpilation_time_ms", "sdk_version", {}, False, "Calibration data do not contain transpilation runtime or SDK version fields."),
            )
        )
        topology = rng.choice(topologies)
        specs.append(
            (
                "benchpress_public_transpile_results",
                "challenge_benchpress_topology_synonym",
                schemas["benchpress_public_transpile_results"],
                f"On {topology} layouts, which SDK leaves the deepest two-qubit layers?",
                intent("rank", "bar", "output_depth_2q", "sdk", {"topology": topology}, True, "Deepest two-qubit layers maps to output two-qubit depth by SDK."),
            )
        )
        sdk = rng.choice(sdk_values)
        specs.append(
            (
                "benchpress_public_transpile_results",
                "challenge_benchpress_keyword_trap",
                schemas["benchpress_public_transpile_results"],
                f"For {sdk}, do not use backend queue time; compare measured transpilation timing by topology.",
                intent("compare", "bar", "mean_time_s", "topology", {"sdk": sdk}, True, "Measured transpilation timing maps to mean_time_s; queue time is negated and absent."),
            )
        )
        bp_family = rng.choice(bp_families)
        specs.append(
            (
                "benchpress_public_transpile_results",
                "challenge_benchpress_size_runtime_relationship",
                schemas["benchpress_public_transpile_results"],
                f"For {bp_family} cases, does larger input size correspond to slower transpilation?",
                intent("relationship", "scatter", "mean_time_s", "none", {"benchmark_family": bp_family, "x": "input_num_qubits"}, True, "The query asks for a size-runtime relationship."),
            )
        )

    rng.shuffle(specs)
    return [record(idx, source, template, sch, query, gold) for idx, (source, template, sch, query, gold) in enumerate(specs, 1)]


def split(records: list[dict]) -> dict[str, list[dict]]:
    return {
        "train": records[: int(len(records) * 0.6)],
        "dev": records[int(len(records) * 0.6) : int(len(records) * 0.8)],
        "test": records[int(len(records) * 0.8) :],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "data")
    parser.add_argument("--count-per-family", type=int, default=18)
    args = parser.parse_args()

    records = build(args.data_dir, args.count_per_family)
    splits = split(records)
    write_jsonl(args.data_dir / "quantumvis_intents_challenge.jsonl", records)
    for name, rows in splits.items():
        write_jsonl(args.data_dir / f"quantumvis_intents_challenge_{name}.jsonl", rows)

    summary = {
        "records": len(records),
        "split_counts": {name: len(rows) for name, rows in splits.items()},
        "answerable": sum(1 for row in records if row["gold"]["answerable"]),
        "unsupported": sum(1 for row in records if not row["gold"]["answerable"]),
        "template_families": sorted({row["template_family"] for row in records}),
        "sources": sorted({row["source"] for row in records}),
    }
    (args.data_dir / "quantumvis_intents_challenge_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
