#!/usr/bin/env python3
"""Create answerability confusion matrices and task-level summaries."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    args = parser.parse_args()

    records = {record["id"]: record for record in load_jsonl(args.records)}
    rows = load_jsonl(args.predictions)

    confusion = defaultdict(Counter)
    task_counts = defaultdict(Counter)
    template_counts = defaultdict(Counter)
    qualitative = []

    for row in rows:
        model = row["model"]
        record = records.get(row["record_id"], {})
        gold = row["gold"]
        pred = row.get("prediction") or {}
        gold_ans = "answerable" if gold.get("answerable") else "unsupported"
        pred_ans = "answerable" if pred.get("answerable") else "unsupported"
        confusion[model][f"{gold_ans}->{pred_ans}"] += 1
        task = gold.get("task_type")
        template = record.get("template_family", "unknown")
        task_counts[(model, task)]["n"] += 1
        template_counts[(model, template)]["n"] += 1
        if row.get("full_match"):
            task_counts[(model, task)]["correct"] += 1
            template_counts[(model, template)]["correct"] += 1
        elif len(qualitative) < 40:
            qualitative.append(
                {
                    "model": model,
                    "record_id": row["record_id"],
                    "template_family": template,
                    "query": row["query"],
                    "gold": json.dumps(gold, ensure_ascii=True),
                    "prediction": json.dumps(pred, ensure_ascii=True),
                    "json_valid": row.get("json_valid"),
                    "full_match": row.get("full_match"),
                }
            )

    confusion_rows = []
    for model, counts in sorted(confusion.items()):
        confusion_rows.append(
            {
                "model": model,
                "answerable_to_answerable": counts["answerable->answerable"],
                "answerable_to_unsupported": counts["answerable->unsupported"],
                "unsupported_to_answerable": counts["unsupported->answerable"],
                "unsupported_to_unsupported": counts["unsupported->unsupported"],
            }
        )

    task_rows = [
        {
            "model": model,
            "gold_task_type": task,
            "n": counts["n"],
            "strict_correct": counts["correct"],
            "strict_accuracy": round(counts["correct"] / counts["n"], 6),
        }
        for (model, task), counts in sorted(task_counts.items())
    ]
    template_rows = [
        {
            "model": model,
            "template_family": template,
            "n": counts["n"],
            "strict_correct": counts["correct"],
            "strict_accuracy": round(counts["correct"] / counts["n"], 6),
        }
        for (model, template), counts in sorted(template_counts.items())
    ]

    args.out_prefix.parent.mkdir(parents=True, exist_ok=True)
    write_csv(args.out_prefix.with_name(args.out_prefix.name + "_answerability_confusion.csv"), confusion_rows)
    write_csv(args.out_prefix.with_name(args.out_prefix.name + "_by_task.csv"), task_rows)
    write_csv(args.out_prefix.with_name(args.out_prefix.name + "_by_template.csv"), template_rows)
    if qualitative:
        write_csv(args.out_prefix.with_name(args.out_prefix.name + "_qualitative_cases.csv"), qualitative)

    print(
        json.dumps(
            {
                "confusion": str(args.out_prefix.with_name(args.out_prefix.name + "_answerability_confusion.csv")),
                "by_task": str(args.out_prefix.with_name(args.out_prefix.name + "_by_task.csv")),
                "by_template": str(args.out_prefix.with_name(args.out_prefix.name + "_by_template.csv")),
                "qualitative": str(args.out_prefix.with_name(args.out_prefix.name + "_qualitative_cases.csv")),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
