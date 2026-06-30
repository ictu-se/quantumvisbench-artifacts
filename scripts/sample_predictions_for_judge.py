#!/usr/bin/env python3
"""Create a balanced candidate-prediction sample for LLM-as-judge runs."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-model", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20260624)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    rows = load_jsonl(args.predictions)
    by_model: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_model[row["model"]].append(row)

    selected = []
    for model in sorted(by_model):
        model_rows = by_model[model]
        correct = [row for row in model_rows if row.get("full_match")]
        incorrect = [row for row in model_rows if not row.get("full_match")]
        k_correct = min(len(correct), args.per_model // 2)
        k_incorrect = min(len(incorrect), args.per_model - k_correct)
        sample = rng.sample(correct, k_correct) + rng.sample(incorrect, k_incorrect)
        if len(sample) < min(args.per_model, len(model_rows)):
            remaining = [row for row in model_rows if row not in sample]
            sample += rng.sample(remaining, min(len(remaining), args.per_model - len(sample)))
        rng.shuffle(sample)
        selected.extend(sample)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for row in selected:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")
    print(json.dumps({"input": str(args.predictions), "output": str(args.out), "rows": len(selected)}, indent=2))


if __name__ == "__main__":
    main()

