#!/usr/bin/env python3
"""Run QV-Verify component ablations on prediction logs."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from apply_query_schema_verifier import (
    detect_metric,
    detect_relationship_x,
    detect_unsupported,
    extract_family,
    extract_scale,
    load_jsonl,
    normalize_prediction,
    score,
)


ABLATIONS = {
    "full": set(),
    "no_unsupported_gate": {"unsupported_gate"},
    "no_metric_phrase": {"metric_phrase_fix"},
    "no_family_filter": {"family_filter_fix"},
    "no_scale_filter": {"scale_filter_fix"},
    "no_variant_group": {"variant_group_fix"},
    "no_variant_filter": {"variant_filter_fix"},
    "no_relationship_axis": {"relationship_axis_fix"},
}


def apply_with_disabled(row: dict, record: dict, known_families: set[str], disabled: set[str]) -> tuple[dict, list[str]]:
    query = row["query"]
    schema_fields = set(record.get("schema", {}).get("fields", []))
    pred = normalize_prediction(row.get("prediction"))
    actions: list[str] = []

    family = extract_family(query, known_families)
    scale = extract_scale(query)
    metric = detect_metric(query)
    unsupported = detect_unsupported(query, schema_fields)

    if unsupported and "unsupported_gate" not in disabled:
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
        pred["reason"] = "Verifier marked the request unsupported because the requested field is absent."
        actions.append("unsupported_gate")
    else:
        pred["answerable"] = True
        if metric and metric in schema_fields and "metric_phrase_fix" not in disabled:
            pred["metric"] = metric
            actions.append("metric_phrase_fix")

    filt = dict(pred.get("filter") or {})
    if family and "family_filter_fix" not in disabled:
        for key in ["circuit_id", "file_name", "base_circuit_id"]:
            if filt.get(key) == family:
                filt.pop(key, None)
        filt["algorithm_family"] = family
        actions.append("family_filter_fix")
    if scale and "scale_filter_fix" not in disabled:
        filt["scale"] = scale
        actions.append("scale_filter_fix")

    query_lower = query.lower()
    mentions_raw_transpiled = "raw and transpiled" in query_lower or "raw or transpiled" in query_lower
    if mentions_raw_transpiled and "variant_group_fix" not in disabled:
        pred["group_by"] = "circuit_variant"
        pred["chart_type"] = "bar" if pred.get("chart_type") not in ("none", None) else pred["chart_type"]
        actions.append("variant_group_fix")
    elif "raw circuits" in query_lower and "variant_filter_fix" not in disabled:
        filt["circuit_variant"] = "raw"
        actions.append("variant_filter_fix")
    elif "transpiled circuits" in query_lower and "variant_filter_fix" not in disabled:
        filt["circuit_variant"] = "transpiled"
        actions.append("variant_filter_fix")

    x_metric, y_metric = detect_relationship_x(query)
    if x_metric and "relationship_axis_fix" not in disabled:
        pred["task_type"] = "relationship"
        pred["chart_type"] = "scatter"
        if y_metric:
            pred["metric"] = y_metric
        filt["x"] = x_metric
        pred["group_by"] = "none"
        actions.append("relationship_axis_fix")

    pred["filter"] = filt
    return pred, sorted(set(actions))


def false_plot(row: dict) -> bool:
    pred = row.get("prediction") or {}
    return not row["gold"].get("answerable") and bool(pred.get("answerable"))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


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
    predictions = load_jsonl(args.predictions)

    summary_rows = []
    detail_rows = []
    for ablation, disabled in ABLATIONS.items():
        model_rows: dict[str, list[dict]] = defaultdict(list)
        for row in predictions:
            record = records[row["record_id"]]
            pred, actions = apply_with_disabled(row, record, known_families, disabled)
            metrics = score(pred, row["gold"])
            item = dict(row)
            item["prediction"] = pred
            item["verifier_actions"] = actions
            item.update(metrics)
            model_rows[row["model"]].append(item)
            detail_rows.append(
                {
                    "ablation": ablation,
                    "model": row["model"],
                    "record_id": row["record_id"],
                    "full_match": metrics["full_match"],
                    "false_plot": false_plot(item),
                    "actions": "|".join(actions),
                }
            )
        for model, rows in sorted(model_rows.items()):
            summary_rows.append(
                {
                    "ablation": ablation,
                    "model": model,
                    "n": len(rows),
                    "strict_correct": sum(row["full_match"] for row in rows),
                    "strict_accuracy": round(sum(row["full_match"] for row in rows) / len(rows), 6),
                    "false_plots": sum(false_plot(row) for row in rows),
                    "answerability_accuracy": round(sum(row["answerable_match"] for row in rows) / len(rows), 6),
                    "metric_accuracy": round(sum(row["metric_match"] for row in rows) / len(rows), 6),
                    "filter_accuracy": round(sum(row["filter_match"] for row in rows) / len(rows), 6),
                }
            )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out, summary_rows)
    detail_path = args.out.with_name(args.out.stem + "_details.csv")
    write_csv(detail_path, detail_rows)
    print(json.dumps({"summary": str(args.out), "details": str(detail_path), "rows": len(summary_rows)}, indent=2))


if __name__ == "__main__":
    main()
