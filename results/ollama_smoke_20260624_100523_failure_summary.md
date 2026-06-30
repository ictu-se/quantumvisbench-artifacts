# QuantumVisBench Failure Analysis

Predictions: `ollama_smoke_20260624_100523.jsonl`

## By Model

| Model | n | Core full | Strict correct | Invalid JSON | False plot | Over-refusal | Wrong task | Wrong metric | Wrong group | Wrong chart | Wrong filter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| deepseek-r1:1.5b | 60 | 0 | 0 | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| granite-code:3b | 60 | 27 | 0 | 0 | 22 | 0 | 26 | 27 | 29 | 27 | 60 |
| llama3.2:3b | 60 | 24 | 0 | 0 | 22 | 0 | 26 | 16 | 28 | 31 | 60 |
| phi3.5:latest | 60 | 5 | 0 | 40 | 8 | 0 | 11 | 10 | 14 | 9 | 20 |
| qwen2.5-coder:3b | 60 | 18 | 5 | 0 | 21 | 0 | 25 | 19 | 34 | 23 | 47 |
| qwen2.5:3b | 60 | 17 | 4 | 0 | 16 | 0 | 23 | 23 | 38 | 10 | 47 |

## Interpretation

- `invalid_json` is a structured-output failure before semantic evaluation.
- `false_plot` means an unsupported quantum-software analytics request was treated as answerable.
- `wrong_filter` is important in this benchmark because raw/transpiled and family filters carry compiler-analytics meaning.
