#!/usr/bin/env python3
"""Run a small cross-family Ollama smoke test for QuantumVisBench intents."""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


DEFAULT_MODELS = [
    "qwen2.5:3b",
    "llama3.2:3b",
    "phi3.5:latest",
    "deepseek-r1:1.5b",
    "granite-code:3b",
]

FIELDS = ["task_type", "chart_type", "metric", "group_by", "filter", "answerable"]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def prompt_for(record: dict) -> str:
    schema_fields = record["schema"]["fields"]
    preferred_metric_fields = [
        "num_qubits",
        "num_clbits",
        "operation_count",
        "measurement_count",
        "single_qubit_count",
        "two_qubit_count",
        "multi_qubit_count",
        "approx_depth",
        "distinct_ops",
        "gate_density",
        "two_qubit_share",
        "estimated_compile_cost",
        "transpilation_time_ms",
        "initial_depth",
        "final_depth",
        "routing_overhead",
        "final_two_qubit_count",
        "median_error_rate",
        "readout_error",
        "t1_us",
        "t2_us",
        "quantum_volume",
        "topology_degree",
        "queue_time_min",
        "success_probability",
        "fidelity",
        "mitigation_gain",
        "execution_time_ms",
        "mean_time_s",
        "median_time_s",
        "min_time_s",
        "max_time_s",
        "stddev_time_s",
        "output_gate_count_2q",
        "output_depth_2q",
        "input_num_qubits",
        "output_num_qubits",
    ]
    metric_fields = [field for field in preferred_metric_fields if field in schema_fields]
    preferred_group_fields = [
        "algorithm_family",
        "algorithm_prefix",
        "scale",
        "circuit_variant",
        "backend",
        "compiler",
        "sdk_name",
        "sdk_version",
        "optimization_level",
        "error_mitigation",
        "job_status",
        "calibration_date",
        "sdk",
        "topology",
        "benchmark_family",
        "benchmark_group",
        "file_name",
        "none",
    ]
    group_fields = [field for field in preferred_group_fields if field == "none" or field in schema_fields]
    return f"""You are an NL2Vis intent parser for quantum software engineering analytics.

Return exactly one JSON object with these keys:
task_type, chart_type, metric, group_by, filter, answerable, reason.

Allowed task_type values: compare, rank, distribution, relationship, filter, aggregate, unsupported.
Allowed chart_type values: bar, line, scatter, histogram, boxplot, table, none.
Allowed metric values: {metric_fields}
Allowed group_by values: {group_fields}
Available table: {record.get("schema", {}).get("table", "qasm_metrics")}
Available fields: {schema_fields}

Use exact field names only. Do not invent aggregate expressions such as median(circuit_depth) or average(...).
If the user says circuit depth, use metric="approx_depth".
If the user says raw or transpiled, use filter.circuit_variant rather than inventing a compiler field.
If the schema is a Benchpress table, do not invent circuit_variant unless that exact field is listed.
If there is no grouping variable, use group_by="none".
Decide answerability using the active schema only. If a requested metric or grouping is not in the available fields, set task_type to unsupported, chart_type to none, answerable to false, and explain briefly. Do not mark backend, runtime, fidelity, mitigation, hardware, or version requests unsupported when the active schema contains the requested field.

User request: {record["query"]}
JSON:"""


def ollama_generate(model: str, prompt: str, timeout: int, num_predict: int, no_think: bool) -> str:
    if no_think:
        prompt = "/no_think\n" + prompt
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": num_predict,
        },
    }
    if no_think:
        payload["think"] = False
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    return result.get("response", "")


def extract_json(text: str) -> tuple[dict | None, str | None]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return None, "no_json_object"
    try:
        return json.loads(match.group(0)), None
    except json.JSONDecodeError as exc:
        return None, f"json_decode_error:{exc.msg}"


def score(pred: dict | None, gold: dict) -> dict:
    if pred is None:
        return {
            "json_valid": False,
            "full_match": False,
            **{f"{field}_match": False for field in FIELDS},
        }
    normalized_pred = dict(pred)
    if normalized_pred.get("group_by") in (None, "", [], {}):
        normalized_pred["group_by"] = "none"
    field_matches = {f"{field}_match": normalized_pred.get(field) == gold.get(field) for field in FIELDS}
    return {
        "json_valid": True,
        "full_match": all(field_matches.values()),
        **field_matches,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--intents",
        type=Path,
        default=repo_root()
        / "manuscripts"
        / "10_quantumvisbench_qse_nl2vis"
        / "data"
        / "quantumvis_seed_intents.jsonl",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=repo_root() / "manuscripts" / "10_quantumvisbench_qse_nl2vis" / "results",
    )
    parser.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--num-predict", type=int, default=256)
    parser.add_argument("--no-think", action="store_true")
    args = parser.parse_args()

    records = load_jsonl(args.intents)[: args.limit]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    out_path = args.out_dir / f"ollama_smoke_{timestamp}.jsonl"
    summary_path = args.out_dir / f"ollama_smoke_{timestamp}_summary.json"

    rows = []
    with out_path.open("w", encoding="utf-8") as out:
        for model in args.models:
            for record in records:
                error = None
                raw = ""
                pred = None
                started = time.time()
                try:
                    raw = ollama_generate(
                        model,
                        prompt_for(record),
                        args.timeout,
                        args.num_predict,
                        args.no_think,
                    )
                    pred, error = extract_json(raw)
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                    error = f"request_error:{type(exc).__name__}:{exc}"
                elapsed = time.time() - started
                metrics = score(pred, record["gold_intent"])
                row = {
                    "model": model,
                    "record_id": record["id"],
                    "query": record["query"],
                    "gold": record["gold_intent"],
                    "prediction": pred,
                    "error": error,
                    "elapsed_sec": round(elapsed, 3),
                    **metrics,
                    "raw_response": raw,
                }
                rows.append(row)
                out.write(json.dumps(row, ensure_ascii=True) + "\n")
                out.flush()
                print(
                    json.dumps(
                        {
                            "model": model,
                            "record_id": record["id"],
                            "json_valid": metrics["json_valid"],
                            "full_match": metrics["full_match"],
                            "error": error,
                            "elapsed_sec": round(elapsed, 3),
                        },
                        ensure_ascii=True,
                    )
                )

    summary = {}
    for model in args.models:
        model_rows = [row for row in rows if row["model"] == model]
        if not model_rows:
            continue
        summary[model] = {
            "n": len(model_rows),
            "json_valid": sum(row["json_valid"] for row in model_rows) / len(model_rows),
            "full_match": sum(row["full_match"] for row in model_rows) / len(model_rows),
            "answerability": sum(row["answerable_match"] for row in model_rows) / len(model_rows),
            "task_type": sum(row["task_type_match"] for row in model_rows) / len(model_rows),
            "metric": sum(row["metric_match"] for row in model_rows) / len(model_rows),
            "chart_type": sum(row["chart_type_match"] for row in model_rows) / len(model_rows),
            "mean_elapsed_sec": sum(row["elapsed_sec"] for row in model_rows) / len(model_rows),
        }
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=True), encoding="utf-8")
    print(json.dumps({"outputs": {"jsonl": str(out_path), "summary": str(summary_path)}}, indent=2))


if __name__ == "__main__":
    main()
