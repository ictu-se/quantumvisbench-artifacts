# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260625_005333.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| codegemma:7b | 36 | 4 | 4 | 0 | 7 | 0 | 21 | 19 | 12 | 15 | 22 |
| gemma3:27b | 36 | 0 | 0 | 0 | 4 | 0 | 16 | 8 | 7 | 8 | 36 |
| granite-code:8b | 36 | 0 | 0 | 0 | 7 | 0 | 24 | 18 | 12 | 18 | 31 |
| mistral-small:24b | 36 | 12 | 12 | 0 | 0 | 0 | 0 | 7 | 12 | 0 | 22 |
| qwen2.5-coder:7b | 36 | 6 | 6 | 0 | 0 | 0 | 13 | 11 | 15 | 3 | 21 |
| qwen2.5:7b | 36 | 1 | 1 | 0 | 5 | 0 | 21 | 11 | 14 | 5 | 19 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
