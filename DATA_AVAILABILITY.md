# Data and model-output availability

## Included in this repository

| Material | Location |
|---|---|
| Confirmatory synthetic Dataset S (schemas, instance rows, reference, generator, independence notes) | `data/fresh/synthetic/` |
| Confirmatory industrial Dataset I: 9 of 12 processed pairs (CC BY 4.0 sources) | `data/fresh/industrial/processed/` |
| Dataset I documentation-derived reference for those 9 pairs, plus the SHA-256 of the complete frozen reference | `data/fresh/industrial/reference_adjudicated.json`, `REFERENCE_README.md` |
| Dataset I clusters, raw-file checksums, manifests | `data/fresh/industrial/clusters.json`, `RAW_CHECKSUMS.sha256`, `final_validation/*MANIFEST*.md` |
| NO_MATCH absence classification (pre-specified secondary analysis) | `final_validation/NO_MATCH_ABSENCE_CLASSES.csv` |
| Development datasets A, B (derived files) and C (synthetic) with references | `data/processed/`, `data/synthetic/`, `data/ground_truth/` |
| Dataset licences, provenance and inventory | `data/metadata/` |
| Frozen protocols, amendments and checksums | `final_validation/`, `experiments/FROZEN_PROTOCOL.md` |
| Aggregate results: summaries, hypothesis tests, CIs, costs, per-model and per-cluster counts, figures, tables | `results/` |
| Inference metadata: status, parse success, token counts, latency (no response content) | `results/final/inference_log.csv` |

## Not included, and why

| Material | Reason | Alternative |
|---|---|---|
| Raw cached LLM responses (MindRouter), including embedding responses | Permission to redistribute MindRouter outputs is pending | Level-2 re-run with new responses, e.g. from a local Ollama server (`REPRODUCIBILITY.md`) |
| Decision-level files that record LLM proposals (chosen source, transformation, confidence) | Derived from the same model outputs | Aggregate and per-cluster results in `results/` |
| Dataset I pairs I_01 (SKAB), I_09 (HAI) and I_12 (Soliterm), with their reference entries and the scripts that embed their documentation | Redistribution terms unresolved (GPL repository without data licence; CC BY-SA) | `scripts/data_prep/fetch_fresh_industrial_raw.py` + `build_fresh_industrial.py`; checksums in `RAW_CHECKSUMS.sha256` and `final_validation/FRESH_DATA_CHECKSUMS.sha256` |
| Reference-construction evidence documents (spot-check evidence, missing-evidence audit, re-review) | They quote provider documentation, including the sources above | Available to reviewers on request |
| Full third-party raw datasets | Large; available from the providers | `scripts/data_prep/download_data.sh`, `fetch_fresh_industrial_raw.py` |
| Console and inference logs, internal working notes, annotation workbooks, manuscript sources | Internal; not needed to use or evaluate VISTA | — |

## Status of reproducibility

- **Publicly reproducible (exactly):** the four confirmatory hypothesis tests, from `results/final/per_cluster.csv`.
- **Publicly re-runnable:** dataset reconstruction, new inference, evaluation and analysis. New model responses need not reproduce the original results exactly.
- **Exact offline reproduction of every number:** requires the non-public reproducibility artifact containing the cached responses. It has been verified locally (byte-identical primary result files) but is not redistributed.
