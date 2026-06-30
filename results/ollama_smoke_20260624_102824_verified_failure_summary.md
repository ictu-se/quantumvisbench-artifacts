# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260624_102824_verified.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| granite-code:3b | 226 | 57 | 57 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 168 |
| llama3.2:3b | 226 | 65 | 65 | 0 | 0 | 0 | 0 | 0 | 23 | 27 | 129 |
| qwen2.5:3b | 226 | 126 | 126 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
