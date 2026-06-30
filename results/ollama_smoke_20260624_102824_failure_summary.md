# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260624_102824.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| granite-code:3b | 226 | 0 | 0 | 2 | 90 | 0 | 97 | 101 | 112 | 112 | 224 |
| llama3.2:3b | 226 | 0 | 0 | 0 | 91 | 0 | 98 | 70 | 95 | 122 | 225 |
| qwen2.5:3b | 226 | 10 | 10 | 0 | 56 | 0 | 72 | 104 | 150 | 38 | 193 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
