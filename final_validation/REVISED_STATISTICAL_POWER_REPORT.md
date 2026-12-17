# Revised statistical power and sufficiency (Dataset I under proposed Amendment 2)

**Date:** 2026-12-15.

**Basis:**
- `results/objective_reference/summary.json` (tier counts);
- `scripts/objective_reference/power_tier2.py` → `results/objective_reference/power_tier2.csv`.

The simulation model and calibration are those of `analysis/power_amendment.py`: the exploratory Dataset C differences, which are optimistic, scaled by 1, 0.5 and 0.25. There are 2000 draws per cell.

**Unchanged:** hypotheses, test (exact two-sided sign-flip on decision-weighted cluster sums), α = 0.05, the Holm family of four, and the cluster definition. These are **planning figures, not results**.

## 1. Inclusion after the evidence rules
| | Amendment 1 (human reference) | Amendment 2 (Tier 1–2) |
|---|---|---|
| Decisions in the confirmatory set | 179 | **122** (90 MATCH, 32 NO_MATCH); Tier 1 = 0 |
| Excluded to exploratory (Tier 3) | — | 57, by first failed rule: R6 pressure reference 15; R3 7; R5 7; R8 7; R1 6; R2 5; R7 4; R10 4 (two also fail R6); R4 2 |
| Independent clusters with ≥ 1 decision (**K_I**) | 10 | **10** |
| Smallest cluster | 9 decisions (I_12) | 5 (I_01, I_12) |
| Largest cluster | 53 (Kelmarsh) | 39 (Kelmarsh: 16 + 6 + 17) |

**Tier 2 decisions per cluster:** I_01 5, I_02 6, Kelmarsh 39, I_05 15, I_07 8, I_08 8, I_09 10, I_10 11, I_11 15, I_12 5.

**No cluster is lost**, so the statistical **resolution** is unchanged. With K_I = 10 and all clusters non-zero:
- the smallest exact two-sided p is 2/2^10 = 0.00195;
- the best Holm-adjusted p for an I test is ≤ 0.0039 < 0.05.

**Zero-difference clusters reduce effective K, and small clusters make them more likely.** At K = 6 no I test can reach significance (best adjusted p 0.0625). A Tier 2 cluster of five decisions × 3 models gives 15 decision rows, so ties between v2 and B8 are probable there. That lowers resolution for H2 in particular.

## 2. Holm power (four-test family)
"0.5 / 1 / 2" is the heterogeneity scale.

| Test | Effect × | Amendment 1 (179, K = 10) | **Amendment 2 (122, K = 10)** |
|---|---|---|---|
| H1-I (v2 vs direct) | 1.0 | 1.00 / 1.00 / 0.85 | **1.00 / 1.00 / 0.79** |
| | 0.5 | 1.00 / 0.80 / 0.23 | **0.98 / 0.71 / 0.18** |
| | 0.25 | 0.66 / 0.18 / 0.05 | **0.47 / 0.13 / 0.04** |
| H2-I (v2 vs B8) | 1.0 | 0.96 / 0.60 / 0.16 | **0.82 / 0.43 / 0.12** |
| | 0.5 | 0.36 / 0.11 / 0.03 | **0.22 / 0.07 / 0.03** |
| H1-S | 1.0 / 0.5 | 1.00 / 1.00 / 0.93 and 1.00 / 0.88 / 0.27 | unchanged (S unaffected) |
| H2-S | 1.0 | 0.94 / 0.60 / 0.16 | unchanged |

## 3. Sufficiency
**H1-I** (VISTA v2 vs direct LLM mapping) **remains adequately powered** at the full or half development effect with moderate heterogeneity. Power drops by roughly 0.05–0.10 relative to Amendment 1.

**H2-I** (VISTA v2 vs the two-valued validator B8) **is under-powered under both amendments**. It is somewhat weaker under Amendment 2: 0.43 against 0.60 at the full effect and nominal heterogeneity. There is a qualitative reason to expect the true H2 effect to be **smaller** in the Tier 2 set than on the development data. The excluded items are the ambiguous ones, especially undocumented pressure references, which is where three-valued abstention differs most from two-valued acceptance. Pre-specified expectation: **H2-I is unlikely to be supported. A non-significant result is not evidence of equivalence.**

**The effect sizes are not estimated from Dataset I.** No result exists, and none was consulted.

## 4. Statement to pre-register with the adoption (if adopted)
> Under Amendment 2 the confirmatory Dataset I set comprises the 122 Tier 2 decisions in 10 independence clusters (`INDUSTRIAL_EVIDENCE_MATRIX.csv`, commit recorded at adoption). The 57 Tier 3 decisions have no reference and are reported only descriptively. The `_incl_indeterminate` sensitivity output of `analysis/confirmatory_v2.py` is not meaningful under Amendment 2 (Tier 3 entries carry no reference) and will not be reported. All other analyses, sensitivity analyses and decision rules are those of Amendment 1.
