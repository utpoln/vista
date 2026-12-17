# Final confirmatory results: VISTA v2, pre-registered evaluation

**Status:** CONFIRMATORY. Single run, frozen code (`v2-freeze`), frozen data (`fresh-data-freeze-r2`), Amendment 1 (clusters, sample size) and Amendment 2 (documentation-derived reference rev2, sha256 `cff1d658…9612`, adopted by the researcher on 2026-12-15 before inference).
**Analysis outputs:** `results/v2/confirmatory_IS/` (primary), `results/v2/confirmatory_IS_SECONDARY_sens_noWithheld/` (pre-specified secondary), `results/v2/confirmatory_IS_sens_{pairclusters,norescore,noI04I06}/` (protocol sensitivity analyses), `results/final/` (descriptive summaries). Checksums: `FINAL_RESULTS_CHECKSUMS.sha256`.

## 1. Inference log (step 1 of the brief)

| | Synthetic (S) | Industrial (I) | Total |
|---|---|---|---|
| Upper bound (12 pairs × 3 models × map+verify) | 72 | 72 | 144 |
| API requests issued | 72 | 71 | **143** |
| HTTP successful responses | 72 | 71 | 143 |
| Failed requests (transport/HTTP) | 0 | 0 | **0** |
| Invalid (unparseable) responses | 1 (S_03, Llama-3.1-8B, verify) | 1 (I_03, Mistral-Small-22B, map) | **2** |
| Missing outputs | 0 | 1 verify not issued (its map was unparseable; by design of the run script) | 1 |
| Prompt + completion tokens | 303,970 | 383,737 | 687,707 |

- **Retry (step 2):** none required and none applicable. The frozen retry covers transport failures only; there were none. Re-running would return the cached responses. The two invalid responses are scored as no output (incorrect) as frozen. **No retry commands are needed.**
- The S_03 verify response belongs to method B4 (self-verification) and does not enter any confirmatory comparison. The I_03 map failure counts as "no output" for all six validator settings of that pair and model.

## 2. Primary hypotheses (Holm over the four tests, as frozen)

Silent error rate = wrong values written / scored decisions (Tier 2). Models pooled. Exact two-sided cluster sign-flip test.

| Test | Comparison | K | Δ silent [95% CI] | p | p_Holm | Result |
|---|---|---|---|---|---|---|
| H1-I | VISTA v2 − direct LLM | 10 | −0.220 [−0.290, −0.167] | 0.0020 | **0.0059** | **Supported** |
| H2-I | VISTA v2 − B8 | 10 | −0.055 [−0.100, −0.022] | 0.0625 | **0.0625** | **Not supported** (inconclusive) |
| H1-S | VISTA v2 − direct LLM | 12 | −0.254 [−0.302, −0.209] | 0.0005 | **0.0020** | **Supported** |
| H2-S | VISTA v2 − B8 | 12 | −0.051 [−0.079, −0.025] | 0.0078 | **0.0156** | **Supported** |

**H2-I:** VISTA v2 wrote fewer wrong values than B8 in 5 of the 10 clusters, more in 0, and both wrote none in 5. With 5 informative clusters the smallest attainable two-sided p is 2/2⁵ = 0.0625, so the pre-registered test could not reach significance on these data. The bootstrap CI excludes zero, but it is not the decision criterion. The result is reported as **not confirmed**, not as supported or as equivalence.

**Secondary analysis without the 3 deliberately withheld NO_MATCH items (336 decisions; pre-specified):** H1-I p_Holm 0.0059 (supported); H2-I Δ −0.048, p_Holm 0.1250 (not supported); S unchanged. No conclusion changes, so the difference is *not material* by the pre-specified criterion.

**Protocol sensitivity analyses** (pair-level clusters; original no-output scoring; Dataset I without I_04/I_06): same direction everywhere, same support decisions; H2-I unadjusted p = 0.0625 in each.

## 3. Methods per dataset (models pooled; 95% cluster-bootstrap CI)

**Dataset I (345 decisions, 10 clusters)**

| Method | Silent | Completeness | Value cov. | Missing | Selective risk | Accuracy |
|---|---|---|---|---|---|---|
| Direct LLM | 0.238 [0.191, 0.300] | 0.647 [0.577, 0.768] | 0.704 | 0.078 | 0.337 | 0.672 |
| B8⁻ (two-valued, no repair) | 0.041 [0.018, 0.071] | 0.647 | 0.507 | 0.226 | 0.080 | 0.722 |
| B8 (two-valued + repair) | 0.072 [0.042, 0.115] | 0.755 [0.690, 0.847] | 0.617 | 0.139 | 0.117 | 0.777 |
| VISTA v1 | 0.017 | 0.562 | 0.423 | 0.301 | 0.041 | 0.646 |
| **VISTA v2** | **0.017 [0.000, 0.042]** | **0.550 [0.322, 0.714]** | 0.414 | 0.310 | 0.042 | 0.638 |
| VISTA v2 + dim. obligations (extension) | 0.043 | 0.550 | 0.441 | 0.310 | 0.099 | 0.635 |

**Dataset S (390 decisions, 12 clusters)**

| Method | Silent | Completeness | Value cov. | Missing | Selective risk | Accuracy |
|---|---|---|---|---|---|---|
| Direct LLM | 0.272 [0.220, 0.331] | 0.728 | 0.849 | 0.026 | 0.320 | 0.703 |
| B8⁻ | 0.044 | 0.689 | 0.590 | 0.221 | 0.074 | 0.736 |
| B8 | 0.069 [0.037, 0.102] | 0.741 | 0.656 | 0.154 | 0.105 | 0.777 |
| VISTA v1 | 0.026 | 0.621 | 0.518 | 0.282 | 0.050 | 0.682 |
| **VISTA v2** | **0.018 [0.003, 0.036]** | **0.641 [0.570, 0.713]** | 0.526 | 0.274 | 0.034 | 0.697 |
| VISTA v2 + dim. | 0.026 | 0.686 | 0.569 | 0.238 | 0.045 | 0.733 |

## 4. Baseline comparisons (paired, cluster bootstrap; unadjusted, descriptive)

| Comparison | I | S |
|---|---|---|
| VISTA v2 − direct, completeness | −0.096 [−0.374, 0.085] | −0.087 [−0.142, −0.025] |
| VISTA v2 − direct, accuracy | −0.035 [−0.225, 0.082] | −0.005 [−0.064, 0.057] |
| VISTA v2 − B8, completeness | −0.205 [−0.427, −0.068] | −0.100 [−0.128, −0.072] |
| VISTA v2 − B8, accuracy | −0.139 [−0.303, −0.040] | −0.079 [−0.101, −0.057] |
| VISTA v2 − B8, missing | +0.171 [0.053, 0.354] | +0.121 [0.094, 0.151] |
| B8 − direct, silent | −0.165 [−0.216, −0.123] | −0.203 [−0.256, −0.153] |
| B8 − direct, completeness | +0.108 [0.030, 0.169] | +0.013 [−0.043, 0.075] |
| VISTA v2 − VISTA v1, silent | 0.000 (identical) | −0.008 [−0.023, 0.000] |

Downstream cell outcomes (Dataset I, per expected target cell): VISTA v2 0.550 correct / 0.020 wrong / 0.430 missing; B8 0.767 / 0.041 / 0.193; direct 0.654 / 0.237 / 0.108.

## 5. Cost–benefit

Expected cost per decision = c_w·silent + c_m·missing. Break-even c_w/c_m (VISTA v2 cheaper above):

| | vs. direct LLM | vs. B8 |
|---|---|---|
| I | 1.05 [0.41, 1.81] | 3.11 [1.24, 8.11] |
| S | 0.98 [0.78, 1.19] | 2.35 [1.64, 4.22] |

At c_w/c_m = 3 VISTA v2 and B8 cost the same within the CI (I +0.006 [−0.113, 0.180]; S −0.033 [−0.103, 0.032]). At c_w/c_m = 10 VISTA v2 is cheaper than B8 (I −0.380 [−0.759, −0.048]; S −0.392 [−0.656, −0.145]).

## 6. Per model (descriptive, not tested)

For each of gpt-oss-120b, Mistral-Small-22B and Llama-3.1-8B on both datasets, VISTA v2 had the lowest silent error rate of the six validator settings (tied with v1 on I) and lower completeness than B8. The completeness price is largest for gpt-oss-120b on I: direct 0.964 → VISTA v2 0.675 (silent 0.087 → 0.009). Full table: Online Resource 1, Table S6; `results/final/per_model.csv`.

## 7. Positive, negative and inconclusive findings

- **Positive (confirmed):** H1 on I and S; H2 on S.
- **Not confirmed / inconclusive:** H2 on I (resolution floor of the exact test with 5 informative clusters).
- **Negative / costs:** VISTA v2 has significantly lower completeness and accuracy than B8 on both datasets and lower completeness than direct mapping on S; it is preferable to B8 only when wrong values cost more than about 2.4–3.1 times missing ones. The dimensional-obligation extension did not improve on VISTA v2. VISTA v2's post-hoc changes did not alter wrong-value decisions on I relative to v1.
