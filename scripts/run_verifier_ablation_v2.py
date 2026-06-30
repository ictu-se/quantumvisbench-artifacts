#!/usr/bin/env python3
"""Run schema-aware verifier v2 ablations."""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from apply_schema_verifier_v2 import apply_verifier
from run_rule_only_baseline import load_jsonl, score


ABLATIONS = {
    "full": set(),
    "no_unsupported_gate": {"unsupported_gate"},
    "no_metric_phrase": {"metric_phrase_fix"},
    "no_group_fix": {"group_fix"},
    "no_task_chart": {"task_chart_fix"},
    "no_family_filter": {"family_filter_fix"},
    "no_backend_filter": {"backend_filter_fix"},
    "no_compiler_filter": {"compiler_filter_fix"},
    "no_mitigation_filter": {"mitigation_filter_fix"},
    "no_relationship_axis": {"relationship_axis_fix"},
}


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

    for ablation, disabled in ABLATIONS.items():
        by_model: dict[str, list[dict]] = defaultdict(list)
        for row in predictions:
            record = records[row["record_id"]]
            verified, actions = apply_verifier(row, record, known_families, disabled)
            metrics = score(verified, row["gold"])
            item = dict(row)
            item["prediction"] = verified
            item["verifier_actions"] = actions
            item.update(metrics)
            by_model[row["model"]].append(item)
        for model, rows in sorted(by_model.items()):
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
    print(json.dumps({"summary": str(args.out), "rows": len(summary_rows)}, indent=2))


if __name__ == "__main__":
    main()
