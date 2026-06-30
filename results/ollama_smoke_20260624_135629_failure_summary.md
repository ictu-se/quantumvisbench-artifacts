# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260624_135629.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| granite-code:3b | 324 | 0 | 0 | 1 | 101 | 0 | 102 | 140 | 37 | 165 | 321 |
| llama3.2:3b | 324 | 5 | 5 | 0 | 101 | 0 | 133 | 112 | 78 | 109 | 296 |
| qwen2.5:3b | 324 | 63 | 63 | 0 | 62 | 1 | 116 | 94 | 56 | 106 | 235 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
