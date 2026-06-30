#!/usr/bin/env python3
"""Analyze QuantumVisBench Ollama smoke outputs."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def norm_none(value):
    if value in ("", None, [], {}):
        return "none"
    return value


def classify(row: dict) -> list[str]:
    gold = row["gold"]
    pred = row.get("prediction")
    if not row["json_valid"] or pred is None:
        return ["invalid_json"]

    tags = []
    pred_answerable = bool(pred.get("answerable"))
    gold_answerable = bool(gold.get("answerable"))
    if not gold_answerable and pred_answerable:
        tags.append("false_plot")
    if gold_answerable and not pred_answerable:
        tags.append("over_refusal")
    if pred.get("task_type") != gold.get("task_type"):
        tags.append("wrong_task_type")
    if pred.get("metric") != gold.get("metric"):
        tags.append("wrong_metric")
    if norm_none(pred.get("group_by")) != norm_none(gold.get("group_by")):
        tags.append("wrong_group_by")
    if pred.get("chart_type") != gold.get("chart_type"):
        tags.append("wrong_chart_type")
    if pred.get("filter") != gold.get("filter"):
        tags.append("wrong_filter")
    if not tags and not row.get("full_match"):
        tags.append("other_mismatch")
    return tags or ["correct"]


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument(
        "--records",
        type=Path,
        default=repo_root()
        / "manuscripts"
        / "10_quantumvisbench_qse_nl2vis"
        / "data"
        / "quantumvis_intents_v1_test.jsonl",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "results",
    )
    args = parser.parse_args()

    records = {record["id"]: record for record in load_jsonl(args.records)}
    predictions = load_jsonl(args.predictions)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    detail_rows = []
    model_counts: dict[str, Counter] = defaultdict(Counter)
    template_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    answerability_counts: dict[str, Counter] = defaultdict(Counter)

    for row in predictions:
        record = records.get(row["record_id"], {})
        tags = classify(row)
        model = row["model"]
        template = record.get("template_family", "unknown")
        gold_answerable = row["gold"].get("answerable")
        for tag in tags:
            model_counts[model][tag] += 1
            template_counts[(model, template)][tag] += 1
            answerability_counts[model][f"gold_answerable={gold_answerable}:{tag}"] += 1
        detail_rows.append(
            {
                "model": model,
                "record_id": row["record_id"],
                "template_family": template,
                "query": row["query"],
                "gold_answerable": gold_answerable,
                "json_valid": row["json_valid"],
                "full_match": row["full_match"],
                "tags": "|".join(tags),
                "gold_task_type": row["gold"].get("task_type"),
                "pred_task_type": (row.get("prediction") or {}).get("task_type"),
                "gold_metric": row["gold"].get("metric"),
                "pred_metric": (row.get("prediction") or {}).get("metric"),
                "gold_group_by": row["gold"].get("group_by"),
                "pred_group_by": (row.get("prediction") or {}).get("group_by"),
                "gold_chart_type": row["gold"].get("chart_type"),
                "pred_chart_type": (row.get("prediction") or {}).get("chart_type"),
                "error": row.get("error"),
            }
        )

    model_rows = []
    for model, counts in sorted(model_counts.items()):
        model_prediction_rows = [row for row in predictions if row["model"] == model]
        total = len(model_prediction_rows)
        model_rows.append(
            {
                "model": model,
                "n": total,
                "core_full_match": sum(row.get("full_match", False) for row in model_prediction_rows),
                **{tag: counts.get(tag, 0) for tag in [
                    "correct",
                    "invalid_json",
                    "false_plot",
                    "over_refusal",
                    "wrong_task_type",
                    "wrong_metric",
                    "wrong_group_by",
                    "wrong_chart_type",
                    "wrong_filter",
                    "other_mismatch",
                ]},
            }
        )

    template_rows = []
    for (model, template), counts in sorted(template_counts.items()):
        total = sum(
            1
            for row in predictions
            if row["model"] == model and records.get(row["record_id"], {}).get("template_family") == template
        )
        template_rows.append(
            {
                "model": model,
                "template_family": template,
                "n": total,
                "correct": counts.get("correct", 0),
                "invalid_json": counts.get("invalid_json", 0),
                "false_plot": counts.get("false_plot", 0),
                "over_refusal": counts.get("over_refusal", 0),
                "wrong_task_type": counts.get("wrong_task_type", 0),
                "wrong_metric": counts.get("wrong_metric", 0),
                "wrong_group_by": counts.get("wrong_group_by", 0),
                "wrong_chart_type": counts.get("wrong_chart_type", 0),
                "wrong_filter": counts.get("wrong_filter", 0),
            }
        )

    stem = args.predictions.stem
    detail_path = args.out_dir / f"{stem}_failure_details.csv"
    model_path = args.out_dir / f"{stem}_failure_by_model.csv"
    template_path = args.out_dir / f"{stem}_failure_by_template.csv"
    summary_path = args.out_dir / f"{stem}_failure_summary.md"

    write_csv(detail_path, detail_rows, list(detail_rows[0].keys()))
    write_csv(model_path, model_rows, list(model_rows[0].keys()))
    write_csv(template_path, template_rows, list(template_rows[0].keys()))

    lines = [
        "# QuantumVisBench Failure Analysis",
        "",
        f"Predictions: `{args.predictions.name}`",
        "",
        "## By Model",
        "",
        "| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in model_rows:
        lines.append(
            f"| {row['model']} | {row['n']} | {row['core_full_match']} | {row['correct']} | {row['invalid_json']} | "
            f"{row['false_plot']} | {row['over_refusal']} | {row['wrong_task_type']} | "
            f"{row['wrong_metric']} | {row['wrong_group_by']} | {row['wrong_chart_type']} | {row['wrong_filter']} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "- `invalid_json` is a structured-output failure before semantic evaluation.",
        "- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.",
        "- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.",
    ]
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "detail_csv": str(detail_path),
        "by_model_csv": str(model_path),
        "by_template_csv": str(template_path),
        "summary_md": str(summary_path),
    }, indent=2))


if __name__ == "__main__":
    main()
