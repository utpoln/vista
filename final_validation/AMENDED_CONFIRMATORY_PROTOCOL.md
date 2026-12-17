# Amended confirmatory protocol: amendment 1 (2026-12-15)

**Amends:** `final_validation/FROZEN_V2_PROTOCOL.md` (tag `v2-freeze`).

**Original archived** unchanged in `archive/protocol_v2_original_20261215/`, together with the analysis script and pipeline as they were, with SHA256SUMS.

**Approval:** decision A1 was approved by the researcher. Expand dataset I to ten genuinely independent industrial families, about 150–180 decisions.

**Timing:** written and committed (tag `amendment-1`) BEFORE any additional family was acquired, and before any annotation, reference or prediction existed for dataset I. No LLM inference has been run on I or S.

**Rationale:** with 6 pairs the industrial hypotheses could not be supported under any outcome, and 3 of the 6 pairs are not independent. See `STATISTICAL_POWER_AND_RESOLUTION_REPORT.md`.

## Unchanged (scientific meaning preserved)
**Frozen implementation:** VISTA v2, unit parser, extractor, prompts, model settings and validation policies (`git diff v2-freeze -- src/ prompts/ configs/` must be empty).

**Primary hypotheses**, tested separately on I (primary) and S (secondary), with proposals from the direct LLM pooled over the three models:
- **H1:** silent error rate of VISTA v2 < direct LLM;
- **H2:** silent error rate of VISTA v2 < B8, the two-valued validator with the v2 components.

**Statistical rule:**
- two-sided exact sign-flip permutation test;
- α = 0.05;
- Holm adjustment over the same four tests;
- supported only if Holm-adjusted p < 0.05 and the difference is negative.

No one-sided tests, no change of α, and no change of the multiplicity family.

**Scoring:**
- missing or unparseable outputs count as no output: no value is written, and the decision is not correct;
- INDETERMINATE items are excluded from the primary analysis;
- results are reported with equal prominence on every metric.

## Changed or newly specified
1. **Statistical cluster = independence group.**
   - Pairs from the same provider, site and data-export system form one cluster, defined in `data/fresh/industrial/clusters.json`. Kelmarsh I_03, I_04 and I_06 are one cluster, `KELMARSH`.
   - Clusters are never created by subdividing a dataset.
   - In S, each pair is a cluster, being an independent design and RNG stream. Its population is the generator, as disclosed.
   - Implemented as `analysis/confirmatory_v2.py --clusters`; without the flag, behaviour is identical to the frozen script (tested).
2. **Fixed sample size: K_I = 10 independent industrial clusters.** These are the 4 existing clusters (SKAB, CIRA, KELMARSH, LBNL) plus **6 new families**, each from a provider not already in I, A, B or C, totalling about 150–180 decisions.
   - Approval A1 said "four additional families". Six are needed because of item 1. This is recorded as a deviation that serves A1's stated goal.
   - **Acquisition stops at 10 clusters.** If fewer than 6 qualifying families can be obtained, K_I is whatever was obtained, and it is fixed before annotation starts.
   - No family is added or removed after annotation starts, and none after any prediction is seen.
3. **New-family inclusion criteria**, from the original §2.1 plus:
   - (a) a provider different from every existing family and from Datasets A, B and C;
   - (b) per-variable documentation by the provider that states the unit;
   - (c) a licence permitting research use. Redistribution is checked separately; where redistribution is not permitted or unclear, the processed files are not released and a reconstruction script is provided instead;
   - (d) 8–20 MTConnect targets per family, built by the unchanged target-construction rule, with distractors.
4. **Family weighting.** The primary statistic is unchanged: the sum of cluster-level count differences, i.e. decision-weighted.
   - Sensitivity (reported, not confirmatory): equal cluster weights, using the per-cluster rate difference (`p_perm_equal_weight`, `p_holm_equal_weight`).
5. **Model aggregation.** The three models' decisions are pooled within a cluster. Per-model results are descriptive.
6. **Zero differences and ties.** Clusters with dₖ = 0 stay in the enumeration, which is equivalent to dropping them. Ties in |T| count as extreme. The number of zero clusters is reported.
7. **Missing inference outputs.**
   - One retry with the streaming transport.
   - After that, the request counts as no output for every method derived from it, so it adds no difference between methods for those decisions.
   - A cluster where all three models fail entirely contributes dₖ = 0. The number of such outputs is reported per cluster and model.
8. **Sensitivity analyses** (reported, not confirmatory):
   - original pair-level clusters;
   - equal cluster weights;
   - without the header-only meters I_04 and I_06;
   - including INDETERMINATE items;
   - original no-output scoring.
9. **Power** (`STATISTICAL_POWER_AND_RESOLUTION_REPORT.md`): stated before the data.
   - H1 is adequately powered at K_I = 10.
   - H2 has power of about 0.3–0.6 even at the optimistic exploratory effect.
   - A non-significant H2 is not evidence of equivalence.

## Order of work (binding)
1. Commit this amendment (tag `amendment-1`).
2. Acquire and build the 6 new families with `scripts/data_prep/build_fresh_industrial.py`, using the unchanged rules. Freeze them with checksums (tag `fresh-data-freeze-r2`).
3. Blinded human annotation by two annotators, then adjudication, then import.
4. Only then: authorised inference on I and S, evaluation, and the analysis via `scripts/run_final_validation.sh analyze I,S`.

## Checksums (added 2026-12-15, after the tag; no content above changed)
- `FROZEN_V2_CHECKSUMS.sha256` stays as frozen. After this amendment, `analysis/confirmatory_v2.py` no longer matches it, **by design**: the `--clusters` option and the equal-weight sensitivity were added. Without `--clusters` the output is identical; this was tested. The original script is at tag `v2-freeze`.
- `FROZEN_V2_PROTOCOL.md` is unchanged. This document is its amendment.
- The amended analysis files are checksummed in `AMENDMENT_1_CHECKSUMS.sha256`. The checksum of this document there is the one at tag `amendment-1`; this section was appended afterwards.
