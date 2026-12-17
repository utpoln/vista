# Frozen protocol: final validation of VISTA v2

**Status:** FROZEN at git tag `v2-freeze`. Checksums of every frozen file are in `final_validation/FROZEN_V2_CHECKSUMS.sha256`; the commit is in `final_validation/FROZEN_V2_COMMIT.txt`.

**Freeze ordering:**
- The freeze precedes the download or inspection of any fresh validation data.
- No fresh industrial documentation was opened before the tag. Fresh synthetic data are generated only after the tag.

**Deviation rule:**
- Every deviation from this protocol must be recorded in `DECISION_LOG.md` with a date and labelled as a deviation.
- No change to the extractor, unit parser, constraints, obligations, repairs, baselines, prompts, inference settings, metrics or statistical procedures is permitted after fresh data are inspected.
- A defect found during the fresh evaluation is **reported as a failure**. The frozen result stays primary, and any corrected analysis is labelled post hoc.

## 1. Frozen components
| Component | Frozen artefact |
|---|---|
| VISTA v2 | `src/vista/` at the tag; `VISTA_VERSION=2`; `VistaConfig.v2()` |
| VISTA v1 (comparison) | the same code with defaults (`VISTA_VERSION=1`, `VistaConfig()`) |
| Full-strength two-valued baselines | `VistaConfig.v2(closed_world=True)` (B8) and the same without repair (B8⁻): same profiles, constraints, parser, repair and gate as v2; UNK is treated as SAT |
| Secondary extension | `VistaConfig.v2(obligation_policy="dimensional")` |
| Prompts | `prompts/system_v1.txt`, `prompts/map_v1.txt`, `prompts/verify_v1.txt` (unchanged since `protocol-freeze`) |
| Inference settings | `configs/models.yaml`: temperature 0, max_tokens 6000, `reasoning_effort: low` for gpt-oss-120b; one response per pair, model and stage; responses cached under SHA-256 keys |
| Models (primary set) | `openai/gpt-oss-120b`, `mistral-small:22b`, `llama3.1:8b`. Optional extension, only if authorised: the other five models of the original study. |
| Evaluation | `scripts/evaluate.py` (`--posthoc` for v1 rows, `--v2` for v2 rows) |
| Scoring and metrics | `src/vista/evaluation/metrics.py`, `src/vista/evaluation/decomposition.py` |
| Analysis | `analysis/confirmatory_v2.py` |

## 2. Data
### 2.1 Fresh industrial families (dataset `I`)
**Inclusion:**
1. Public dataset with a licence permitting research use and redistribution of schema-level metadata and short samples.
2. Documentation (data card, readme or paper) giving a per-variable description, and for numeric measurements the unit.
3. Industrial measurement semantics: machines, process plants, energy or power equipment, or manufacturing.
4. At least 4 documented measurement variables.
5. Not used in Datasets A–C, not used in development, and not opened by the assistant before the freeze. Datasets used before are listed in `FRESH_INDUSTRIAL_DATASET_MANIFEST.md`.

**Target construction** (fixed rule, applied from documentation only):
- For each family, MTConnect 2.7 DataItem targets (type, sub-type, units, statistic) are chosen for the documented measurement variables.
- Each family also gets *distractor* targets with no source: a sibling quantity of the same dimension, a different statistic, or a different pressure reference or actual/commanded role where MTConnect defines one. That way non-matches and realistic traps are present.
- The builder must not run VISTA, any baseline or any LLM on a family before its reference is adjudicated. The build scripts only write schemas.

**Exclusion:**
- families yielding fewer than 8 decisions;
- documentation that is not machine-readable or not openly accessible (recorded in the manifest).

**Target size:** 5–8 families, about 100–150 decisions, subject to feasibility. A shortfall is reported, not padded.

### 2.2 Fresh synthetic stress tests (dataset `S`)
- **Generator:** a new latent-world generator, written in a separate authoring context. That context received only the schema file format, the MTConnect type table and public unit standards, and was instructed not to read the VISTA source, the extractor vocabulary or Datasets B/C.
- **Coverage:** unseen unit spellings, ambiguous quantity kinds, pressure references, identifiers, temporal roles and measurement aggregation, plus cases where no VISTA constraint applies, so that VISTA is not favoured by construction.
- **Reference:** derived from the latent world, never from a validator.
- **Freeze:** the generated dataset is frozen (checksums) before any method is run on it.

### 2.3 Reference annotation (dataset `I`)
1. Two independent human annotators with industrial-measurement expertise annotate the **blinded** package `INDEPENDENT_ANNOTATION_PACKAGE.xlsx` (source documentation and target definitions only; no AI answer, no prediction).
2. An adjudicator resolves disagreements. Outcomes: one reference; several defensible references (`alternatives`); or INDETERMINATE.
3. `scripts/import_fresh_annotations.py` computes Cohen's κ per field and writes `data/fresh/industrial/reference_adjudicated.json`. It refuses to write if any item lacks an adjudicated decision.
4. AI agents must not annotate, pre-fill or adjudicate. No AI-drafted reference is produced for dataset `I`.

## 3. Hypotheses (confirmatory; tested once)
Each is tested separately on `I` (primary) and `S` (secondary). The proposer is the direct LLM, with proposals pooled over the three primary models.
- **H1:** silent error rate (wrong values ÷ decisions) of VISTA v2 < direct LLM.
- **H2:** silent error rate of VISTA v2 < B8 (full-strength two-valued with repair, v2 components).

Decision rule:
- two-sided sign-flip permutation test over schema pairs;
- Holm adjustment over the four tests (H1, H2 × I, S);
- a hypothesis is supported if the Holm-adjusted p < 0.05 and the difference is negative.

With few schema pairs, the attainable p-values are limited; for 6 families the minimum two-sided p is 2/64 ≈ 0.031. This limitation is reported, not circumvented.

**Reported with equal prominence, without a superiority test:**
- value-writing coverage, value completeness and missing required values;
- accuracy (transformation-aware) and selective risk (wrong ÷ written);
- cell outcomes per expected cell, and spurious cells;
- expected cost at c_w/c_m ∈ {0.5, 1, 2, 3, 5, 10};
- break-even ratios with bootstrap intervals;
- VISTA v1, B8⁻ and the dimensional extension.

**Expectation stated in advance:** VISTA v2 will have *lower* completeness than B8. The confirmatory question is whether its additional reduction of wrong values holds on unseen data.

## 4. Statistics
- **Unit of resampling:** the schema pair (cluster bootstrap), B = 10 000 resamples, seed 20261215, percentile intervals.
- **Primary scoring:**
  - missing or unparseable responses are incorrect;
  - INDETERMINATE items are excluded;
  - sensitivity analyses: including them, and the original scoring (`--no-rescore`).
- **Inference failures:** one retry with the streaming transport (as in the original study). After that, the item is counted as no output.
- **Industrial families × models:** the primary analysis pools models. Per-model results are descriptive.

## 5. Reporting
- **Labels:** frozen (T0/T1), post hoc (T2), exploratory (v2 on existing held-out data), independently verified reference results (after the human review of Dataset B), and fresh confirmatory results (this protocol).
- **Failure reporting:** failed hypotheses and defects found are reported in the abstract-level summary.
