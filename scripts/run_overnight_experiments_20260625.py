#!/usr/bin/env python3
"""Run overnight QuantumVisBench experiments until the 06:00 local deadline."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
RESULTS = PROJECT / "results" / "overnight_20260625"
LOG_PATH = RESULTS / "overnight.log"
MANIFEST_PATH = RESULTS / "overnight_manifest.json"
STATUS_PATH = RESULTS / "overnight_status.md"


def now() -> datetime:
    return datetime.now()


def deadline() -> datetime:
    target = now().replace(hour=6, minute=0, second=0, microsecond=0)
    if target <= now():
        target += timedelta(days=1)
    return target


DEADLINE = deadline()


def seconds_left() -> float:
    return (DEADLINE - now()).total_seconds()


def log(message: str) -> None:
    line = f"[{now().strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as out:
        out.write(line + "\n")


def latest(pattern: str, since: set[str] | None = None) -> Path | None:
    files = sorted(RESULTS.glob(pattern), key=lambda path: path.stat().st_mtime)
    if since is not None:
        files = [path for path in files if str(path) not in since]
    return files[-1] if files else None


def read_json(path: Path | None) -> dict | list | None:
    if not path or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def run_task(name: str, args: list[str], min_remaining_min: int) -> dict:
    task = {
        "name": name,
        "command": args,
        "started": now().isoformat(timespec="seconds"),
        "deadline": DEADLINE.isoformat(timespec="seconds"),
        "skipped": False,
        "returncode": None,
        "elapsed_sec": None,
        "outputs": {},
    }
    if seconds_left() < min_remaining_min * 60:
        task["skipped"] = True
        task["reason"] = f"less than {min_remaining_min} minutes remain"
        log(f"SKIP {name}: {task['reason']}")
        return task

    before_jsonl = {str(path) for path in RESULTS.glob("ollama_smoke_*.jsonl")}
    before_summary = {str(path) for path in RESULTS.glob("ollama_smoke_*_summary.json")}
    log(f"START {name}: {' '.join(args)}")
    started = time.time()
    with LOG_PATH.open("a", encoding="utf-8") as out:
        process = subprocess.Popen(
            args,
            cwd=PROJECT,
            stdout=out,
            stderr=subprocess.STDOUT,
            text=True,
        )
        while process.poll() is None:
            if seconds_left() <= 0:
                process.terminate()
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                log(f"TERMINATED {name}: reached 06:00 deadline")
                break
            time.sleep(15)
    task["returncode"] = process.returncode
    task["elapsed_sec"] = round(time.time() - started, 3)
    task["finished"] = now().isoformat(timespec="seconds")
    out_jsonl = latest("ollama_smoke_*.jsonl", before_jsonl)
    out_summary = latest("ollama_smoke_*_summary.json", before_summary)
    if out_jsonl:
        task["outputs"]["jsonl"] = str(out_jsonl)
    if out_summary:
        task["outputs"]["summary"] = str(out_summary)
        task["summary"] = read_json(out_summary)
    log(f"FINISH {name}: rc={task['returncode']} elapsed={task['elapsed_sec']}s")
    return task


def run_simple(name: str, args: list[str], min_remaining_min: int) -> dict:
    task = {
        "name": name,
        "command": args,
        "started": now().isoformat(timespec="seconds"),
        "skipped": False,
        "returncode": None,
        "elapsed_sec": None,
    }
    if seconds_left() < min_remaining_min * 60:
        task["skipped"] = True
        task["reason"] = f"less than {min_remaining_min} minutes remain"
        log(f"SKIP {name}: {task['reason']}")
        return task
    log(f"START {name}: {' '.join(args)}")
    started = time.time()
    with LOG_PATH.open("a", encoding="utf-8") as out:
        completed = subprocess.run(args, cwd=PROJECT, stdout=out, stderr=subprocess.STDOUT, text=True)
    task["returncode"] = completed.returncode
    task["elapsed_sec"] = round(time.time() - started, 3)
    task["finished"] = now().isoformat(timespec="seconds")
    log(f"FINISH {name}: rc={task['returncode']} elapsed={task['elapsed_sec']}s")
    return task


def write_status(manifest: dict) -> None:
    lines = [
        "# Overnight experiment status",
        "",
        f"- Started: {manifest['started']}",
        f"- Deadline: {manifest['deadline']}",
        f"- Last update: {now().isoformat(timespec='seconds')}",
        "",
        "## Tasks",
        "",
    ]
    for task in manifest["tasks"]:
        state = "skipped" if task.get("skipped") else f"rc={task.get('returncode')}"
        lines.append(f"- {task['name']}: {state}")
        if task.get("outputs", {}).get("summary"):
            lines.append(f"  summary: `{task['outputs']['summary']}`")
    STATUS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    manifest = {
        "started": now().isoformat(timespec="seconds"),
        "deadline": DEADLINE.isoformat(timespec="seconds"),
        "project": str(PROJECT),
        "tasks": [],
    }
    log("Overnight experiment runner started")
    log(f"Deadline: {DEADLINE.strftime('%Y-%m-%d %H:%M:%S')}")

    nonthinking_models = [
        "qwen2.5:7b",
        "qwen2.5-coder:7b",
        "granite-code:8b",
        "codegemma:7b",
        "mistral-small:24b",
        "gemma3:27b",
    ]
    qwen3_models = ["qwen3:8b", "qwen3:14b", "qwen3:30b-a3b"]
    jobs = [
        (
            "challenge_large_cross_family",
            [
                sys.executable,
                "scripts/run_ollama_intent_smoke.py",
                "--intents",
                "data/quantumvis_intents_challenge_test.jsonl",
                "--out-dir",
                str(RESULTS),
                "--models",
                *nonthinking_models,
                "--limit",
                "36",
                "--timeout",
                "300",
                "--num-predict",
                "220",
            ],
            35,
            "data/quantumvis_intents_challenge_test.jsonl",
        ),
        (
            "challenge_qwen3_no_think",
            [
                sys.executable,
                "scripts/run_ollama_intent_smoke.py",
                "--intents",
                "data/quantumvis_intents_challenge_test.jsonl",
                "--out-dir",
                str(RESULTS),
                "--models",
                *qwen3_models,
                "--limit",
                "36",
                "--timeout",
                "300",
                "--num-predict",
                "220",
                "--no-think",
            ],
            35,
            "data/quantumvis_intents_challenge_test.jsonl",
        ),
        (
            "benchpress_large_cross_family",
            [
                sys.executable,
                "scripts/run_ollama_intent_smoke.py",
                "--intents",
                "data/quantumvis_intents_benchpress_public_test.jsonl",
                "--out-dir",
                str(RESULTS),
                "--models",
                *nonthinking_models,
                "--limit",
                "55",
                "--timeout",
                "300",
                "--num-predict",
                "220",
            ],
            55,
            "data/quantumvis_intents_benchpress_public_test.jsonl",
        ),
        (
            "benchpress_qwen3_no_think",
            [
                sys.executable,
                "scripts/run_ollama_intent_smoke.py",
                "--intents",
                "data/quantumvis_intents_benchpress_public_test.jsonl",
                "--out-dir",
                str(RESULTS),
                "--models",
                *qwen3_models,
                "--limit",
                "55",
                "--timeout",
                "300",
                "--num-predict",
                "220",
                "--no-think",
            ],
            45,
            "data/quantumvis_intents_benchpress_public_test.jsonl",
        ),
    ]

    challenge_outputs: list[str] = []
    for name, command, min_remaining, records in jobs:
        task = run_task(name, command, min_remaining)
        manifest["tasks"].append(task)
        if task.get("outputs", {}).get("jsonl") and "challenge" in name:
            challenge_outputs.append(task["outputs"]["jsonl"])
        if task.get("outputs", {}).get("jsonl"):
            manifest["tasks"].append(
                run_simple(
                    f"{name}_failure_analysis",
                    [
                        sys.executable,
                        "scripts/analyze_ollama_failures.py",
                        "--predictions",
                        task["outputs"]["jsonl"],
                        "--records",
                        records,
                        "--out-dir",
                        str(RESULTS),
                    ],
                    10,
                )
            )
        MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")
        write_status(manifest)

    if challenge_outputs and seconds_left() > 35 * 60:
        merged = RESULTS / "challenge_large_merged_for_judge.jsonl"
        with merged.open("w", encoding="utf-8") as out:
            for path_text in challenge_outputs:
                path = Path(path_text)
                if path.exists():
                    out.write(path.read_text(encoding="utf-8"))
        sample = RESULTS / "judge32_challenge_large_sample.jsonl"
        manifest["tasks"].append(
            run_simple(
                "sample_challenge_large_for_judge",
                [
                    sys.executable,
                    "scripts/sample_predictions_for_judge.py",
                    "--predictions",
                    str(merged),
                    "--out",
                    str(sample),
                    "--per-model",
                    "3",
                    "--seed",
                    "625",
                ],
                10,
            )
        )
        manifest["tasks"].append(
            run_simple(
                "qwen3_32b_judge_challenge_large_sample",
                [
                    sys.executable,
                    "scripts/run_llm_as_judge.py",
                    "--predictions",
                    str(sample),
                    "--records",
                    "data/quantumvis_intents_challenge_test.jsonl",
                    "--out-dir",
                    str(RESULTS),
                    "--judge-model",
                    "qwen3:32b",
                    "--timeout",
                    "300",
                    "--num-predict",
                    "160",
                    "--no-think",
                ],
                25,
            )
        )

    manifest["finished"] = now().isoformat(timespec="seconds")
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")
    write_status(manifest)
    log("Overnight experiment runner finished")


if __name__ == "__main__":
    main()
