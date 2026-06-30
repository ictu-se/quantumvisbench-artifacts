# v2 Expanded Final Status

Generated: 2026-06-25

This folder contains the clean full-v2 expanded Qwen-family audit used by the manuscript after the late partial `results/v2_expanded_20260625/` scratch run was found incomplete.

## Protocol

- Intent split: `data/quantumvis_intents_v2_test.jsonl`
- Records: 324
- Models: `qwen2.5:7b`, `qwen2.5-coder:7b`, `qwen3:8b`, `qwen3:14b`
- Runner: `scripts/run_ollama_intent_smoke.py`
- Options: `--limit 324 --timeout 300 --num-predict 220 --no-think`

## Primary Artifacts

- Predictions: `ollama_smoke_20260625_221806.jsonl`
- Summary: `ollama_smoke_20260625_221806_summary.json`
- Failure analysis: `ollama_smoke_20260625_221806_failure_summary.md`
- Verified predictions: `ollama_smoke_20260625_221806_v2_verified.jsonl`

## Raw Summary

| Model | n | JSON valid | Strict full | Answerability | Task | Metric | Chart |
|---|---:|---:|---:|---:|---:|---:|---:|
| `qwen3:14b` | 324 | 1.000 | 0.392 | 0.948 | 0.787 | 0.725 | 0.948 |
| `qwen3:8b` | 324 | 1.000 | 0.370 | 0.772 | 0.559 | 0.688 | 0.716 |
| `qwen2.5-coder:7b` | 324 | 0.988 | 0.318 | 0.781 | 0.633 | 0.731 | 0.769 |
| `qwen2.5:7b` | 324 | 0.994 | 0.309 | 0.830 | 0.494 | 0.679 | 0.756 |

## Verified Summary

| Model | n | Strict full | Answerability | Task | Metric | Chart | Filter | False plot |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen2.5:7b` | 324 | 0.694 | 0.948 | 0.948 | 0.870 | 0.941 | 0.806 | 0 |
| `qwen3:8b` | 324 | 0.540 | 0.948 | 0.948 | 0.870 | 0.941 | 0.657 | 0 |
| `qwen3:14b` | 324 | 0.537 | 0.948 | 0.948 | 0.870 | 0.941 | 0.670 | 0 |
| `qwen2.5-coder:7b` | 324 | 0.485 | 0.948 | 0.948 | 0.870 | 0.941 | 0.605 | 0 |

## Manuscript Use

These results are integrated in `manuscript_latex/main.tex` in the full-v2 raw and verified tables. They supplement, but do not replace, the cross-family Benchpress and challenge audits.
