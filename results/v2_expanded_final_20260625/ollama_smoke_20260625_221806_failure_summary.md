# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260625_221806.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen2.5-coder:7b | 324 | 103 | 103 | 4 | 27 | 40 | 115 | 83 | 51 | 71 | 132 |
| qwen2.5:7b | 324 | 100 | 100 | 2 | 44 | 9 | 162 | 102 | 40 | 77 | 122 |
| qwen3:14b | 324 | 127 | 127 | 0 | 13 | 4 | 69 | 89 | 84 | 17 | 112 |
| qwen3:8b | 324 | 120 | 120 | 0 | 63 | 11 | 143 | 101 | 49 | 92 | 128 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
