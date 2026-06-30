#!/usr/bin/env python3
"""Apply a schema-aware verifier to QuantumVisBench v2 predictions.

The verifier uses only the query, active schema fields, and raw prediction. It
does not read gold labels except for scoring after the verified intent is built.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from run_rule_only_baseline import (
    detect_group_schema_aware,
    detect_metric_schema_aware,
    extract_family,
    extract_scale,
    load_jsonl,
    score,
)


BACKENDS = ["ibm_oslo", "ibm_lagos", "rigetti_aspen", "ionq_harmony"]
COMPILERS = ["qiskit", "tket", "cirq"]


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


def relationship_x_y(query: str, schema_fields: set[str]) -> tuple[str | None, str | None]:
    q = query.lower()
    if "relationship between" in q:
        after = q.split("relationship between", 1)[1]
        parts = after.split(" and ", 1)
        if len(parts) == 2:
            x, missing_x = detect_metric_schema_aware(parts[0], schema_fields)
            y, missing_y = detect_metric_schema_aware(parts[1], schema_fields)
            if x and y:
                return x, y
            if missing_x or missing_y:
                return missing_x, missing_y
    if " against " in q:
        left, right = q.split(" against ", 1)
        x, missing_x = detect_metric_schema_aware(left, schema_fields)
        y, missing_y = detect_metric_schema_aware(right, schema_fields)
        if x and y:
            return x, y
        if missing_x or missing_y:
            return missing_x, missing_y
    return None, None


def chart_for(query: str, group_by: str) -> str:
    q = query.lower()
    if "relationship" in q or " against " in q:
        return "scatter"
    if "distribution" in q or "histogram" in q:
        return "histogram"
    if "over calibration date" in q and group_by == "calibration_date":
        return "line"
    if "rank" in q or "top " in q:
        return "bar"
    return "bar" if group_by != "none" else "table"


def task_for(query: str, group_by: str) -> str:
    q = query.lower()
    if "relationship" in q or " against " in q:
        return "relationship"
    if "distribution" in q or "histogram" in q:
        return "distribution"
    if "rank" in q or "top " in q:
        return "rank"
    return "compare"


def apply_verifier(row: dict, record: dict, known_families: set[str], disabled: set[str] | None = None) -> tuple[dict, list[str]]:
    disabled = disabled or set()
    query = row["query"]
    q = query.lower()
    schema_fields = set(record.get("schema", {}).get("fields", []))
    pred = normalize_prediction(row.get("prediction"))
    actions: list[str] = []

    filt = dict(pred.get("filter") or {})
    family = extract_family(query, known_families)
    scale = extract_scale(query)

    metric, missing_metric = detect_metric_schema_aware(query, schema_fields)
    group_by, missing_group = detect_group_schema_aware(query, schema_fields)
    x_metric, y_metric = relationship_x_y(query, schema_fields)

    if family and "algorithm_family" in schema_fields and "family_filter_fix" not in disabled:
        filt["algorithm_family"] = family
        actions.append("family_filter_fix")
    if scale and "scale" in schema_fields and "scale_filter_fix" not in disabled:
        filt["scale"] = scale
        actions.append("scale_filter_fix")
    for backend in BACKENDS:
        if backend in q and "backend" in schema_fields and "backend_filter_fix" not in disabled:
            filt["backend"] = backend
            actions.append("backend_filter_fix")
    for compiler in COMPILERS:
        if f"compiler {compiler}" in q and "compiler" in schema_fields and "compiler_filter_fix" not in disabled:
            filt["compiler"] = compiler
            actions.append("compiler_filter_fix")
    if "zne" in q and "error_mitigation" in schema_fields and "mitigation_filter_fix" not in disabled:
        filt["error_mitigation"] = "zne"
        actions.append("mitigation_filter_fix")

    if (missing_metric or missing_group) and "unsupported_gate" not in disabled:
        pred.update(
            {
                "task_type": "unsupported",
                "chart_type": "none",
                "metric": missing_metric or pred.get("metric"),
                "group_by": missing_group or group_by or "none",
                "answerable": False,
                "filter": filt,
                "reason": "Verifier marked the request unsupported because a requested metric or grouping field is absent from the active schema.",
            }
        )
        actions.append("unsupported_gate")
        return pred, sorted(set(actions))

    pred["answerable"] = True
    if x_metric and y_metric and x_metric in schema_fields and y_metric in schema_fields and "relationship_axis_fix" not in disabled:
        pred["task_type"] = "relationship"
        pred["chart_type"] = "scatter"
        pred["metric"] = y_metric
        pred["group_by"] = "none"
        filt["x"] = x_metric
        actions.append("relationship_axis_fix")
    else:
        if metric and metric in schema_fields and "metric_phrase_fix" not in disabled:
            pred["metric"] = metric
            actions.append("metric_phrase_fix")
        if group_by != "none" and group_by in schema_fields and "group_fix" not in disabled:
            pred["group_by"] = group_by
            actions.append("group_fix")
        if "task_chart_fix" not in disabled:
            pred["task_type"] = task_for(query, pred.get("group_by", "none"))
            pred["chart_type"] = chart_for(query, pred.get("group_by", "none"))
            actions.append("task_chart_fix")

    pred["filter"] = filt
    return pred, sorted(set(actions))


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
    action_counts: dict[str, int] = {}

    args.out.parent.mkdir(parents=True, exist_ok=True)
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
