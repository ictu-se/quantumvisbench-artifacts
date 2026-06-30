# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260625_011149.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen3:14b | 36 | 7 | 7 | 0 | 2 | 0 | 17 | 11 | 7 | 6 | 16 |
| qwen3:30b-a3b | 36 | 0 | 0 | 36 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen3:8b | 36 | 17 | 17 | 0 | 4 | 0 | 8 | 7 | 14 | 8 | 16 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
