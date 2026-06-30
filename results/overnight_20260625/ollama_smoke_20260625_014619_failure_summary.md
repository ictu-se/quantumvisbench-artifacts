# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260625_014619.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen3:14b | 55 | 26 | 26 | 0 | 1 | 0 | 1 | 7 | 10 | 1 | 20 |
| qwen3:30b-a3b | 55 | 0 | 0 | 55 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen3:8b | 55 | 23 | 23 | 0 | 1 | 0 | 1 | 7 | 28 | 1 | 20 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
