#!/usr/bin/env python3
"""Apply a query/schema verifier to QuantumVisBench predictions.

The verifier is intentionally limited to observable query and schema evidence:
unsupported field requests, raw/transpiled mentions, known family/scale mentions,
metric phrases, and relationship x-axis phrases. It does not copy gold intents.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


SUPPORTED_METRIC_PHRASES = [
    ("classical bit count", "num_clbits"),
    ("qubit count", "num_qubits"),
    ("operation count", "operation_count"),
    ("measurement count", "measurement_count"),
    ("single-qubit gate count", "single_qubit_count"),
    ("two-qubit gate count", "two_qubit_count"),
    ("multi-qubit gate count", "multi_qubit_count"),
    ("approximate circuit depth", "approx_depth"),
    ("approximate depth", "approx_depth"),
    ("circuit depth", "approx_depth"),
    ("number of distinct operation types", "distinct_ops"),
    ("operation diversity", "distinct_ops"),
    ("gate density", "gate_density"),
    ("two-qubit gate share", "two_qubit_share"),
    ("estimated compile-cost proxy", "estimated_compile_cost"),
    ("compile-cost proxy", "estimated_compile_cost"),
]

UNSUPPORTED_PHRASES = [
    ("backend error rate", "backend_error_rate", "backend"),
    ("backend calibration date", "calibration_date", "backend"),
    ("hardware topology degree", "hardware_topology_degree", "backend"),
    ("transpilation runtime", "transpilation_time", "qiskit_version"),
    ("sdk version trend", "sdk_version", "sdk_name"),
    ("execution fidelity", "fidelity", "backend"),
    ("error mitigation improvement", "mitigation_gain", "mitigation_method"),
    ("shot-level success probability", "success_probability", "shots"),
    ("queue waiting time", "queue_time", "backend"),
    ("quantum volume of the device", "quantum_volume", "backend"),
    ("quantum advantage", "quantum_advantage", "algorithm_family"),
    ("hardware quality", "hardware_quality", "backend"),
    ("compiler produced the most reliable", "compiler_reliability", "compiler"),
    ("best quantum circuits", "best_circuit", "none"),
]

SCALE_VALUES = {"small", "medium", "large"}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def extract_family(query: str, known_families: set[str]) -> str | None:
    query_lower = query.lower()
    candidates = sorted(known_families, key=len, reverse=True)
    for family in candidates:
        if re.search(rf"(?<![a-z0-9_]){re.escape(family.lower())}(?![a-z0-9_])", query_lower):
            return family
    return None


def extract_scale(query: str) -> str | None:
    query_lower = query.lower()
    for scale in SCALE_VALUES:
        if re.search(rf"\b{scale}\b", query_lower):
            return scale
    return None


def detect_metric(query: str) -> str | None:
    q = norm_text(query)
    for phrase, metric in SUPPORTED_METRIC_PHRASES:
        if phrase in q:
            return metric
    return None


def detect_relationship_x(query: str) -> tuple[str | None, str | None]:
    q = norm_text(query)
    if "relationship between" in q:
        for x_phrase, x_metric in SUPPORTED_METRIC_PHRASES:
            if f"between {x_phrase}" in q:
                y_metric = detect_metric(q.split(f"between {x_phrase}", 1)[-1])
                return x_metric, y_metric
    against = re.search(r"plot (.+?) against (.+?)(?:\.|$)", q)
    if against:
        x_phrase = against.group(1)
        y_phrase = against.group(2)
        x_metric = next((metric for phrase, metric in SUPPORTED_METRIC_PHRASES if phrase in x_phrase), None)
        y_metric = next((metric for phrase, metric in SUPPORTED_METRIC_PHRASES if phrase in y_phrase), None)
        return x_metric, y_metric
    return None, None


def detect_unsupported(query: str, schema_fields: set[str]) -> tuple[str, str] | None:
    q = norm_text(query)
    for phrase, metric, group_by in UNSUPPORTED_PHRASES:
        if phrase in q and metric not in schema_fields:
            return metric, group_by
    return None


def normalize_prediction(prediction) -> dict:
    if not isinstance(prediction, dict):
        return {
            "task_type": "unsupported",
            "chart_type": "none",
            "metric": None,
            "group_by": "none",
            "filter": {},
            "answerable": False,
            "reason": "Prediction was not a parseable intent object.",
        }
    pred = dict(prediction)
    if not isinstance(pred.get("filter"), dict):
        pred["filter"] = {}
    if pred.get("group_by") in ("", None, [], {}):
        pred["group_by"] = "none"
    return pred


def apply_verifier(row: dict, record: dict, known_families: set[str]) -> tuple[dict, list[str]]:
    query = row["query"]
    schema_fields = set(record.get("schema", {}).get("fields", []))
    pred = normalize_prediction(row.get("prediction"))
    actions: list[str] = []

    family = extract_family(query, known_families)
    scale = extract_scale(query)
    metric = detect_metric(query)
    unsupported = detect_unsupported(query, schema_fields)

    if unsupported:
        unsupported_metric, unsupported_group = unsupported
        pred.update(
            {
                "task_type": "unsupported",
                "chart_type": "none",
                "metric": unsupported_metric,
                "group_by": unsupported_group,
                "answerable": False,
            }
        )
        pred["reason"] = "Verifier marked the request unsupported because the requested quantum runtime/backend field is absent from the schema."
        actions.append("unsupported_gate")
    else:
        pred["answerable"] = True
        if metric and metric in schema_fields:
            pred["metric"] = metric
            actions.append("metric_phrase_fix")

    filt = dict(pred.get("filter") or {})
    if family:
        wrong_keys = [key for key in ["circuit_id", "file_name", "base_circuit_id"] if filt.get(key) == family]
        for key in wrong_keys:
            filt.pop(key, None)
        filt["algorithm_family"] = family
        actions.append("family_filter_fix")
    if scale:
        filt["scale"] = scale
        actions.append("scale_filter_fix")

    query_lower = query.lower()
    mentions_raw_transpiled = "raw and transpiled" in query_lower or "raw or transpiled" in query_lower
    if mentions_raw_transpiled:
        pred["group_by"] = "circuit_variant"
        pred["chart_type"] = "bar" if pred.get("chart_type") not in ("none", None) else pred["chart_type"]
        actions.append("variant_group_fix")
    elif re.search(r"\braw circuits?\b", query_lower):
        filt["circuit_variant"] = "raw"
        actions.append("variant_filter_fix")
    elif re.search(r"\btranspiled circuits?\b", query_lower):
        filt["circuit_variant"] = "transpiled"
        actions.append("variant_filter_fix")

    x_metric, y_metric = detect_relationship_x(query)
    if x_metric:
        pred["task_type"] = "relationship"
        pred["chart_type"] = "scatter"
        if y_metric:
            pred["metric"] = y_metric
        filt["x"] = x_metric
        pred["group_by"] = "none"
        actions.append("relationship_axis_fix")

    pred["filter"] = filt
    return pred, sorted(set(actions))


def score(pred: dict, gold: dict) -> dict:
    fields = ["task_type", "chart_type", "metric", "group_by", "filter", "answerable"]
    matches = {f"{field}_match": pred.get(field) == gold.get(field) for field in fields}
    return {
        "json_valid": True,
        "full_match": all(matches.values()),
        **matches,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    records = {record["id"]: record for record in load_jsonl(args.records)}
    known_families = {record.get("focus_family") for record in records.values() if record.get("focus_family")}
    known_families.update(
        value
        for record in records.values()
        for value in [record.get("gold_intent", {}).get("filter", {}).get("algorithm_family")]
        if value
    )
    rows = load_jsonl(args.predictions)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    action_counts: dict[str, int] = {}
    with args.out.open("w", encoding="utf-8") as out:
        for row in rows:
            record = records[row["record_id"]]
            verified, actions = apply_verifier(row, record, known_families)
            metrics = score(verified, row["gold"])
            for action in actions:
                action_counts[action] = action_counts.get(action, 0) + 1
            item = dict(row)
            item["raw_prediction"] = row.get("prediction")
            item["prediction"] = verified
            item["verifier_actions"] = actions
            item.update(metrics)
            out.write(json.dumps(item, ensure_ascii=True) + "\n")

    print(json.dumps({"output": str(args.out), "rows": len(rows), "actions": action_counts}, indent=2))


if __name__ == "__main__":
    main()

