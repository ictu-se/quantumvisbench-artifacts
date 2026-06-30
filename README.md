# QuantumVisBench Zenodo Artifact Package

This package contains the data and reproducibility artifacts for:

**QuantumVisBench: A Diagnostic Benchmark for Natural-Language Visual Analytics in Quantum Software Engineering**

The manuscript should report distilled information: tables, figures, and interpretation.
This package contains the underlying data path from raw records to reproducible information:

1. source and derived benchmark tables;
2. generated NL2Vis intent records and train/dev/test splits;
3. local model prediction outputs;
4. verifier and rule-only baseline outputs;
5. failure-analysis CSV files used to produce manuscript tables;
6. scripts needed to rebuild the datasets, run baselines, run verifiers, and recompute summaries.

## Directory Layout

- `data/`
  - Raw and benchmark-level data used by the paper.
  - Includes QASM-derived circuit metrics, synthetic v2 schema tables, Benchpress-derived measured transpilation records, and NL2Vis intent JSONL splits.

- `scripts/`
  - Python scripts for dataset generation, Ollama model runs, verifier application, rule-only baselines, ablation, LLM-as-judge sampling, and failure analysis.
  - Python bytecode caches are intentionally excluded.

- `results/`
  - Curated prediction and analysis outputs used in the final manuscript.
  - This is not a dump of every exploratory run. It contains the main v1/v2, rule-only, verifier, cross-family, Benchpress, challenge, and judge-audit artifacts needed to reproduce the reported tables.

- `third_party_notes/`
  - Notes for third-party sources. The original Benchpress repository is not bundled; only the derived CSV used by the paper is included in `data/`.

## Main Dataset Files

- `data/qasm_metrics.csv`
- `data/qasm_metrics_v1.csv`
- `data/quantumvis_v2_qasm_static.csv`
- `data/quantumvis_v2_transpilation_runs.csv`
- `data/quantumvis_v2_backend_calibrations.csv`
- `data/quantumvis_v2_execution_trials.csv`
- `data/benchpress_public_transpile_results.csv`

## Main Intent Splits

- `data/quantumvis_intents_v1*.jsonl`
- `data/quantumvis_intents_v2*.jsonl`
- `data/quantumvis_intents_benchpress_public*.jsonl`
- `data/quantumvis_intents_challenge*.jsonl`

## Primary Result Artifacts

The final manuscript traces its main tables to these groups:

- v1 smoke/full test:
  - `results/ollama_smoke_20260624_100523*`
  - `results/ollama_smoke_20260624_102824*`

- v1 verifier:
  - `results/ollama_smoke_20260624_102824_verified*`
  - `results/verifier_ablation_v1_test*`

- v2 initial full test and verifier:
  - `results/ollama_smoke_20260624_135629*`
  - `results/ollama_smoke_20260624_135629_v2_verified.jsonl`

- v2 expanded Qwen-family run:
  - `results/v2_expanded_final_20260625/ollama_smoke_20260625_221806*`

- Benchpress and challenge cross-family runs:
  - `results/overnight_20260625/ollama_smoke_20260625_005333*`
  - `results/overnight_20260625/ollama_smoke_20260625_011149*`
  - `results/overnight_20260625/ollama_smoke_20260625_012049*`
  - `results/overnight_20260625/ollama_smoke_20260625_014619*`

- Rule-only baselines:
  - `results/rule_only_*`

- LLM-as-judge audit:
  - `results/overnight_20260625/llm_judge_20260625_015904*`

## Third-Party Source Note

The Benchpress-derived CSV is built from public Benchpress previous-result artifacts.
The original Benchpress README is included under `third_party_notes/`.
When using this package, cite Benchpress and its associated publication as described in that README.

## Recommended Zenodo Metadata

- Upload type: Dataset
- Title: QuantumVisBench: Data and Reproducibility Artifacts for Natural-Language Visual Analytics in Quantum Software Engineering
- Keywords: NL2Vis; quantum software engineering; visual analytics; benchmark; intent parsing; LLM evaluation; Ollama; verifier
- Suggested license for generated benchmark artifacts: CC-BY-4.0, unless repository-level licensing is set differently before release.

