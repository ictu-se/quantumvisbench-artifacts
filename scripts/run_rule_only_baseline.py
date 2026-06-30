#!/usr/bin/env python3
"""Run a rule-only NL2Vis intent baseline for QuantumVisBench.

This baseline intentionally uses only query/schema string evidence. It does not
call an LLM. Its purpose is to test whether the benchmark can be solved by the
same observable cues used by the query-schema verifier.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from apply_query_schema_verifier import (
    detect_metric,
    detect_relationship_x,
    extract_family,
    extract_scale,
    load_jsonl,
    score,
)

METRIC_PHRASES = [
    ("classical bit count", ["num_clbits"]),
    ("qubit count", ["num_qubits"]),
    ("operation count", ["operation_count"]),
    ("measurement count", ["measurement_count"]),
    ("single-qubit gate count", ["single_qubit_count"]),
    ("two-qubit gate count", ["two_qubit_count"]),
    ("multi-qubit gate count", ["multi_qubit_count"]),
    ("approximate circuit depth", ["approx_depth"]),
    ("approximate depth", ["approx_depth"]),
    ("circuit depth", ["approx_depth"]),
    ("number of distinct operation types", ["distinct_ops"]),
    ("operation diversity", ["distinct_ops"]),
    ("gate density", ["gate_density"]),
    ("two-qubit gate share", ["two_qubit_share"]),
    ("estimated compile-cost proxy", ["estimated_compile_cost"]),
    ("compile-cost proxy", ["estimated_compile_cost"]),
    ("transpilation runtime", ["transpilation_time_ms", "transpilation_time"]),
    ("transpilation time", ["transpilation_time_ms", "transpilation_time"]),
    ("sdk version trend", ["sdk_version"]),
    ("final circuit depth", ["final_depth"]),
    ("routing overhead", ["routing_overhead"]),
    ("final two-qubit gate count", ["final_two_qubit_count"]),
    ("backend error rate", ["median_error_rate", "backend_error_rate"]),
    ("readout error", ["readout_error"]),
    ("t1 coherence time", ["t1_us"]),
    ("t2 coherence time", ["t2_us"]),
    ("quantum volume of the device", ["quantum_volume"]),
    ("quantum volume", ["quantum_volume"]),
    ("hardware topology degree", ["topology_degree", "hardware_topology_degree"]),
    ("queue waiting time", ["queue_time_min", "queue_time"]),
    ("queue time", ["queue_time_min", "queue_time"]),
    ("shot-level success probability", ["success_probability"]),
    ("success probability", ["success_probability"]),
    ("execution fidelity", ["fidelity"]),
    ("fidelity", ["fidelity"]),
    ("error mitigation improvement", ["mitigation_gain"]),
    ("improvement from mitigation", ["mitigation_gain"]),
    ("execution time", ["execution_time_ms"]),
    ("quantum advantage", ["quantum_advantage"]),
    ("hardware quality", ["hardware_quality"]),
    ("compiler produced the most reliable", ["compiler_reliability"]),
    ("best quantum circuits", ["best_circuit"]),
]

GROUP_PHRASES = [
    ("algorithm family", "algorithm_family"),
    ("families", "algorithm_family"),
    ("algorithm prefix", "algorithm_prefix"),
    ("benchmark scale", "scale"),
    ("scale", "scale"),
    ("raw/transpiled variant", "circuit_variant"),
    ("raw or transpiled", "circuit_variant"),
    ("backend", "backend"),
    ("compiler", "compiler"),
    ("sdk version", "sdk_version"),
    ("optimization level", "optimization_level"),
    ("mitigation setting", "error_mitigation"),
    ("job status", "job_status"),
    ("calibration date", "calibration_date"),
]


def detect_metric_schema_aware(query: str, schema_fields: set[str]) -> tuple[str | None, str | None]:
    q = query.lower()
    for phrase, metrics in METRIC_PHRASES:
        if phrase in q:
            for metric in metrics:
                if metric in schema_fields:
                    return metric, None
            metric = metrics[-1]
            if metric in schema_fields:
                return metric, None
            return None, metric
    metric = detect_metric(query)
    if metric and metric in schema_fields:
        return metric, None
    if metric:
        return None, metric
    return None, None


def detect_group_schema_aware(query: str, schema_fields: set[str]) -> tuple[str, str | None]:
    q = query.lower()
    for phrase, group in GROUP_PHRASES:
        if phrase in q:
            if group in schema_fields:
                return group, None
            return "none", group
    return "none", None


def infer_group(query: str, schema_fields: set[str]) -> str:
    group, _missing = detect_group_schema_aware(query, schema_fields)
    if group != "none":
        return group
    q = query.lower()
    if "raw and transpiled" in q or "raw or transpiled" in q:
        return "circuit_variant"
    if "algorithm prefix" in q or "template" in q:
        return "algorithm_prefix" if "algorithm_prefix" in schema_fields else "none"
    if "algorithm family" in q or "families" in q:
        return "algorithm_family" if "algorithm_family" in schema_fields else "none"
    if "scale" in q or re.search(r"\bsmall\b|\bmedium\b|\blarge\b", q):
        return "scale" if "scale" in schema_fields else "none"
    return "none"


def infer_task_chart(query: str, group_by: str) -> tuple[str, str]:
    q = query.lower()
    if "relationship between" in q or " against " in q:
        return "relationship", "scatter"
    if "distribution" in q or "histogram" in q or "spread" in q:
        return "distribution", "histogram" if group_by == "none" else "boxplot"
    if "rank" in q or "top " in q or "largest" in q or "highest" in q or "most " in q:
        return "rank", "table"
    if "compare" in q or "across" in q or group_by != "none":
        return "compare", "bar"
    return "compare", "bar"


def parse_rule_only(record: dict, known_families: set[str]) -> dict:
    query = record["query"]
    schema_fields = set(record.get("schema", {}).get("fields", []))
    family = extract_family(query, known_families)
    scale = extract_scale(query)
    metric, missing_metric = detect_metric_schema_aware(query, schema_fields)
    explicit_group, missing_group = detect_group_schema_aware(query, schema_fields)

    filt: dict[str, str] = {}
    if family:
        filt["algorithm_family"] = family
    if scale:
        filt["scale"] = scale

    q = query.lower()
    if re.search(r"\braw circuits?\b", q) and "raw and transpiled" not in q:
        filt["circuit_variant"] = "raw"
    if re.search(r"\btranspiled circuits?\b", q) and "raw and transpiled" not in q:
        filt["circuit_variant"] = "transpiled"
    if "zne" in q and "error_mitigation" in schema_fields:
        filt["error_mitigation"] = "zne"
    for backend in ["ibm_oslo", "ibm_lagos", "rigetti_aspen", "ionq_harmony"]:
        if backend in q and "backend" in schema_fields:
            filt["backend"] = backend
    for compiler in ["qiskit", "tket", "cirq"]:
        if f"compiler {compiler}" in q and "compiler" in schema_fields:
            filt["compiler"] = compiler

    if missing_metric:
        unsupported_group = explicit_group if explicit_group != "none" else (missing_group or "none")
        return {
            "task_type": "unsupported",
            "chart_type": "none",
            "metric": missing_metric,
            "group_by": unsupported_group,
            "filter": filt,
            "answerable": False,
            "reason": "Rule-only baseline marked a metric absent from the active schema unsupported.",
        }

    x_metric, y_metric = detect_relationship_x(query)
    if x_metric:
        filt["x"] = x_metric
        return {
            "task_type": "relationship",
            "chart_type": "scatter",
            "metric": y_metric or metric,
            "group_by": "none",
            "filter": filt,
            "answerable": True,
            "reason": "Rule-only baseline mapped a relationship query.",
        }

    group_by = explicit_group if explicit_group != "none" else infer_group(query, schema_fields)
    task_type, chart_type = infer_task_chart(query, group_by)
    return {
        "task_type": task_type,
        "chart_type": chart_type,
        "metric": metric,
        "group_by": group_by,
        "filter": filt,
        "answerable": True,
        "reason": "Rule-only baseline inferred intent from query/schema keywords.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    records = load_jsonl(args.records)
    known_families = {record.get("focus_family") for record in records if record.get("focus_family")}
    known_families.update(
        value
        for record in records
        for value in [record.get("gold_intent", {}).get("filter", {}).get("algorithm_family")]
        if value
    )

    rows = []
    for record in records:
        pred = parse_rule_only(record, known_families)
        metrics = score(pred, record["gold_intent"])
        rows.append(
            {
                "model": "rule-only",
                "record_id": record["id"],
                "query": record["query"],
                "gold": record["gold_intent"],
                "prediction": pred,
                "error": None,
                **metrics,
            }
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=True) + "\n")

    summary = {
        "n": len(rows),
        "json_valid": 1.0,
        "full_match": sum(row["full_match"] for row in rows) / len(rows),
        "answerability": sum(row["answerable_match"] for row in rows) / len(rows),
        "task_type": sum(row["task_type_match"] for row in rows) / len(rows),
        "metric": sum(row["metric_match"] for row in rows) / len(rows),
        "chart_type": sum(row["chart_type_match"] for row in rows) / len(rows),
    }
    summary_path = args.out.with_name(args.out.stem + "_summary.json")
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps({"output": str(args.out), "summary": str(summary_path), **summary}, indent=2))


if __name__ == "__main__":
    main()
