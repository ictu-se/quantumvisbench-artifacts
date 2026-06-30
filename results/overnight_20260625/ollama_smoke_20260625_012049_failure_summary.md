# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260625_012049.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| codegemma:7b | 55 | 3 | 3 | 0 | 7 | 0 | 7 | 6 | 16 | 16 | 41 |
| gemma3:27b | 55 | 0 | 0 | 1 | 1 | 0 | 1 | 6 | 7 | 1 | 54 |
| granite-code:8b | 55 | 4 | 4 | 0 | 7 | 0 | 7 | 6 | 15 | 7 | 48 |
| mistral-small:24b | 55 | 14 | 14 | 0 | 1 | 0 | 1 | 7 | 15 | 1 | 29 |
| qwen2.5-coder:7b | 55 | 14 | 14 | 0 | 0 | 0 | 0 | 7 | 25 | 0 | 30 |
| qwen2.5:7b | 55 | 6 | 6 | 0 | 1 | 0 | 1 | 7 | 27 | 1 | 39 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
