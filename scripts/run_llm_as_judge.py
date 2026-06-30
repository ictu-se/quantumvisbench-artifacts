#!/usr/bin/env python3
"""Use a local Ollama model as a judge for QuantumVisBench predictions."""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def extract_json(text: str) -> tuple[dict | None, str | None]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return None, "no_json_object"
    try:
        return json.loads(match.group(0)), None
    except json.JSONDecodeError as exc:
        return None, f"json_decode_error:{exc.msg}"


def normalize_verdict(verdict: dict | None) -> dict | None:
    if not verdict:
        return verdict
    issue_type = verdict.get("issue_type")
    semantic_correct = bool(verdict.get("semantic_correct"))
    if semantic_correct and issue_type != "correct":
        verdict["semantic_correct"] = False
    elif not semantic_correct and issue_type == "correct":
        verdict["issue_type"] = "other"
    return verdict


def call_ollama(model: str, prompt: str, timeout: int, num_predict: int, no_think: bool) -> str:
    if no_think:
        prompt = "/no_think\n" + prompt
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "think": False if no_think else None,
        "options": {
            "temperature": 0,
            "num_predict": num_predict,
        },
    }
    payload = {key: value for key, value in payload.items() if value is not None}
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    return result.get("response", "")


def judge_prompt(row: dict, record: dict) -> str:
    return f"""You are an expert judge for natural-language visual analytics over quantum software engineering data.

Evaluate whether the predicted intent correctly captures the user's visualization request.

Available schema fields:
{record.get("schema", {}).get("fields", [])}

Important judging rules:
- A prediction may be semantically correct even if the wording of the reason differs.
- The metric, task type, answerability, and filters must match the user's request.
- Filters matter. If the request mentions a family, scale, raw circuits, or transpiled circuits, the prediction must preserve that filter.
- If the request asks for backend, hardware, runtime, SDK version, fidelity, mitigation, shots, queue time, quantum advantage, or another field absent from the schema, the correct answer is unsupported with chart_type="none" and answerable=false.
- For relationship/scatter requests, the y metric may appear as metric and the x variable may appear in filter.x.

Return exactly one JSON object with these keys:
semantic_correct, answerability_correct, filter_correct, metric_correct, chart_correct, issue_type, rationale.

Allowed issue_type values:
correct, invalid_json, false_plot, over_refusal, wrong_task_type, wrong_metric, wrong_filter, wrong_chart, partial, other.

Consistency constraints:
- Choose exactly one issue_type from the allowed list. Do not return a comma-separated list.
- If semantic_correct is true, issue_type must be "correct".
- If semantic_correct is false, issue_type must not be "correct".
- Mark semantic_correct false when answerability, required filter, task type, or metric is wrong.
- Keep rationale to one short sentence.

User request:
{row.get("query")}

Gold intent:
{json.dumps(row.get("gold"), ensure_ascii=False)}

Predicted intent:
{json.dumps(row.get("prediction"), ensure_ascii=False)}

Prediction parse error:
{row.get("error")}

Judge JSON:"""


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
    parser.add_argument("--judge-model", default="qwen3:8b")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--num-predict", type=int, default=384)
    parser.add_argument("--no-think", action="store_true")
    args = parser.parse_args()

    records = {record["id"]: record for record in load_jsonl(args.records)}
    rows = load_jsonl(args.predictions)
    if args.limit:
        rows = rows[: args.limit]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    out_path = args.out_dir / f"llm_judge_{timestamp}.jsonl"
    summary_path = args.out_dir / f"llm_judge_{timestamp}_summary.json"

    judged = []
    with out_path.open("w", encoding="utf-8") as out:
        for row in rows:
            record = records.get(row["record_id"], {})
            raw = ""
            verdict = None
            error = None
            started = time.time()
            try:
                raw = call_ollama(
                    args.judge_model,
                    judge_prompt(row, record),
                    args.timeout,
                    args.num_predict,
                    args.no_think,
                )
                verdict, error = extract_json(raw)
                verdict = normalize_verdict(verdict)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                error = f"request_error:{type(exc).__name__}:{exc}"
            elapsed = time.time() - started
            item = {
                "judge_model": args.judge_model,
                "candidate_model": row.get("model"),
                "record_id": row.get("record_id"),
                "template_family": record.get("template_family"),
                "query": row.get("query"),
                "exact_full_match": row.get("full_match"),
                "gold": row.get("gold"),
                "prediction": row.get("prediction"),
                "judge_verdict": verdict,
                "judge_error": error,
                "elapsed_sec": round(elapsed, 3),
                "raw_judge_response": raw,
            }
            judged.append(item)
            out.write(json.dumps(item, ensure_ascii=True) + "\n")
            out.flush()
            print(
                json.dumps(
                    {
                        "candidate_model": item["candidate_model"],
                        "record_id": item["record_id"],
                        "semantic_correct": (verdict or {}).get("semantic_correct"),
                        "issue_type": (verdict or {}).get("issue_type"),
                        "judge_error": error,
                        "elapsed_sec": item["elapsed_sec"],
                    },
                    ensure_ascii=True,
                )
            )

    by_model: dict[str, dict] = {}
    for model in sorted({item["candidate_model"] for item in judged}):
        model_rows = [item for item in judged if item["candidate_model"] == model]
        valid_judges = [item for item in model_rows if item["judge_verdict"]]
        by_model[model] = {
            "n": len(model_rows),
            "judge_valid": len(valid_judges) / len(model_rows) if model_rows else 0,
            "semantic_correct": sum(bool(item["judge_verdict"].get("semantic_correct")) for item in valid_judges)
            / len(valid_judges)
            if valid_judges
            else 0,
            "answerability_correct": sum(bool(item["judge_verdict"].get("answerability_correct")) for item in valid_judges)
            / len(valid_judges)
            if valid_judges
            else 0,
            "filter_correct": sum(bool(item["judge_verdict"].get("filter_correct")) for item in valid_judges)
            / len(valid_judges)
            if valid_judges
            else 0,
            "metric_correct": sum(bool(item["judge_verdict"].get("metric_correct")) for item in valid_judges)
            / len(valid_judges)
            if valid_judges
            else 0,
            "chart_correct": sum(bool(item["judge_verdict"].get("chart_correct")) for item in valid_judges)
            / len(valid_judges)
            if valid_judges
            else 0,
        }

    summary = {
        "judge_model": args.judge_model,
        "predictions": str(args.predictions),
        "n": len(judged),
        "by_model": by_model,
        "outputs": {
            "jsonl": str(out_path),
            "summary": str(summary_path),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
