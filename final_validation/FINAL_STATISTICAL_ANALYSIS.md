# Final statistical analysis (pre-registered protocol, executed unchanged)

## Protocol as executed
- **Hypotheses:** H1 (VISTA v2 < direct LLM) and H2 (VISTA v2 < B8, the two-valued validator with VISTA v2 components and repair) on the silent error rate. Each is tested on Dataset I (primary) and Dataset S (secondary): **4 tests**.
- **Test:** exact two-sided cluster sign-flip permutation test on cluster-level differences (pooled over 3 models), full enumeration (2¹⁰ for I, 2¹² for S).
- **Multiplicity:** Holm over the 4 tests (original family, unchanged).
- **Decision rule:** supported iff p_Holm < 0.05 and the difference is negative.
- **CIs:** percentile cluster bootstrap, B = 10,000, seed 20261215.
- **Units:** 10 independent clusters for I (Kelmarsh I_03/I_04/I_06 = one cluster; `data/fresh/industrial/clusters.json`, fixed by Amendment 1), 12 for S.
- **Scored decisions:** Tier 2 only (I: 115 per model = 83 with source + 32 NO_MATCH; S: 130 per model).
- **Missing output:** unparseable or absent output is scored as no output (not correct).
- **Implementation:** `analysis/confirmatory_v2.py` (matches `AMENDMENT_1_CHECKSUMS.sha256`), run via `scripts/run_final_validation.sh analyze "I,S"`; log `experiments/logs/final_analyze_IS.out` (exit 0).

## Results

| Test | Δ | 95% CI | p (exact) | Holm multiplier | p_Holm | Decision |
|---|---|---|---|---|---|---|
| H1-S | −0.254 | [−0.302, −0.209] | 0.000488 | ×4 | 0.00195 | supported |
| H1-I | −0.220 | [−0.290, −0.167] | 0.00195 | ×3 | 0.00586 | supported |
| H2-S | −0.051 | [−0.079, −0.025] | 0.00781 | ×2 | 0.0156 | supported |
| H2-I | −0.055 | [−0.100, −0.022] | 0.0625 | ×1 | 0.0625 | **not supported** |

Effect sizes: risk ratio VISTA v2/direct 0.07 on both datasets (93% reduction); VISTA v2/B8 0.24 (I) and 0.26 (S).

## Resolution of the H2-I test
Cluster-level differences VISTA v2 − B8 on I: 5 negative, 0 positive, 5 zero. Zero differences do not change under sign flips, so the null distribution has 2⁵ distinct values and the minimum two-sided p is 2/32 = 0.0625. The pre-registered power report (`REVISED_STATISTICAL_POWER_REPORT.md`) had stated low power for H2-I. The bootstrap CI excluding zero is not the decision criterion and is not used to claim support.

## Pre-specified secondary analysis (Addendum A)
Excluding the 3 deliberately withheld NO_MATCH items (336 decisions): H1-I −0.214, p_Holm 0.0059 (supported); H2-I −0.048 [−0.100, −0.010], p_Holm 0.1250 (not supported); S unchanged. Materiality criterion (change of any support decision): **not material**.

## Protocol sensitivity analyses (unadjusted p)
| Analysis | H1-I Δ (p) | H2-I Δ (p) |
|---|---|---|
| Pair-level clusters (K = 12) | −0.220 (0.0010) | −0.055 (0.0625) |
| Original no-output scoring | −0.220 (0.0020) | −0.055 (0.0625) |
| Without header-only meters I_04, I_06 | −0.217 (0.0020) | −0.069 (0.0625) |

## Analyses not reported as confirmatory
- `*_incl_indeterminate.csv` outputs (scoring Tier 3 items) are produced by the frozen script but are not reported, per Addendum A (Tier 3 has no reference).
- Per-model, per-cluster, accuracy, completeness, selective-risk, cell-level and cost analyses are descriptive and unadjusted.
- Nothing was changed in code, references, data, hypotheses or analysis settings after inference.
