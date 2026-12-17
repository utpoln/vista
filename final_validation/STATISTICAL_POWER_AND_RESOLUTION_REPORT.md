# Statistical power and resolution report (amendment 1)

**Code:** `analysis/power_amendment.py`. Deterministic (seed 20261215).

**Outputs:** `results/power_amendment/`:
- `resolution.csv`, `zeros.csv`;
- `calibration_exploratory.csv`;
- `holm_power.csv`, `power_unadjusted.csv`, `power_empirical.csv`.

**Data used:** no fresh data. Calibration uses only the EXPLORATORY per-pair differences on the existing B/C decisions.

**Written:** 2026-12-15. This was before any additional industrial family was acquired, and before any annotation or prediction on dataset I.

## 1. The frozen test, verified
**Statistic** (`analysis/confirmatory_v2.py`):
- T = Σₖ dₖ, where dₖ = (wrong values of VISTA v2) − (wrong values of the comparator) in cluster k.
- The three models are pooled inside each cluster.
- T is therefore a decision-weighted sum of count differences.

**p-value:**
- two-sided: p = #{s ∈ {±1}ᴷ : |Σ sₖdₖ| ≥ |T|} / 2ᴷ;
- exact enumeration for K ≤ 16;
- ties with the observed value count as extreme (≥, tolerance 1e‑12), so the observed sign vector is always included.

**Independent check:** `perm_p` was checked against a separate brute-force enumeration for K = 6 and 10, and agrees exactly.

**Smallest attainable p** (all clusters favour VISTA): **2/2ᴷ**.

| Clusters K | 5 | 6 | 7 | 8 | 9 | 10 | 12 |
|---|---|---|---|---|---|---|---|
| Smallest p | 0.0625 | 0.0313 | 0.0156 | 0.0078 | 0.0039 | 0.0020 | 0.0005 |

## 2. Holm's step-down procedure, not the worst-case multiplier
**Procedure:**
- Holm orders the four primary p-values.
- It multiplies the i-th smallest by (4 − i + 1).
- It enforces monotonicity with a running maximum.

The project's `holm()` was checked against an independent implementation over all combinations tested.

**Best case for the two industrial tests:** both synthetic tests are smaller and take the multipliers 4 and 3. The I tests then receive multipliers 2 and 1. However, the running maximum lifts the last one to the third one's value, so both I tests get adjusted p = 2 · 2/2ᴷ.

| K_I | 6 | 7 | 8 | 10 |
|---|---|---|---|---|
| Best Holm-adjusted p for both I tests | **0.0625** (cannot reach 0.05) | 0.031 | 0.016 | **0.0039** |

**Conclusion:**
- The original statement in decision A1 is confirmed, and it already accounted for the sequential procedure.
- With K_I = 6, no outcome can support an I hypothesis.

## 3. Zero differences and ties
**Zero differences.** A cluster with dₖ = 0 contributes nothing to any signed sum. Each sign pattern of the non-zero clusters is therefore counted 2^z times, once for each sign assignment of the z zero clusters.
- The p-value equals the p-value computed on the K − z non-zero clusters (`zeros.csv`). For example, K = 10 with 2 zeros gives a smallest p of 0.0078, the same as K = 8.
- Zero clusters therefore reduce resolution.
- In the exploratory data, 27–50% of clusters had VISTA v2 and B8 exactly tied. That matters for H2.

**Ties in |T|.** Counting them as extreme makes the test conservative (valid, possibly slightly above nominal).

## 4. Are the clusters independent?
**Dataset I.**
- Three of the six existing pairs (I_03 turbine SCADA, I_04 grid meter, I_06 production meter) come from the same provider, wind farm, data platform (Greenbyte) and documentation conventions.
- Their errors are likely correlated: the same naming style, and the same ambiguities such as tanphi/cosphi and kWh/kW.
- Counting them as three clusters would inflate the effective sample size. Amendment 1 therefore merges them into **one** cluster (`data/fresh/industrial/clusters.json`).
- The six existing pairs are thus 4 independent clusters, and **six** new families from distinct providers are needed for 10 independent clusters. Approval A1 said "four additional", but its stated goal was ten genuinely independent families, and the instruction not to inflate clusters takes precedence. The deviation is recorded here and in the amendment.

**Dataset S.**
- The 12 pairs are hand-specified designs, each simulated with its own RNG stream (`default_rng([20261215, i])`), with no shared latent state.
- They are therefore independent clusters *conditional on the generator*. The population they represent is the generator's design space, not real industrial schemas.
- They share one author's design priors. That affects external validity, not the validity of the within-S test.

## 5. Power
Power was estimated by simulation, applying the frozen statistic and the Holm rule exactly. The industrial clusters were assumed to have about 16 targets × 3 models ≈ 48 decision rows each, and S its actual sizes.

**Calibration.** EXPLORATORY per-pair differences in silent-error rate on Dataset C (40 pairs):
- v2 − direct: mean −0.270, SD 0.098, 100% negative;
- v2 − B8: mean −0.061, SD 0.061, 72.5% negative and 27.5% zero.

These data informed v2, so the calibrated effects are **optimistic**.

**Scenarios:**
- (a) Normal model for the per-family effect, with mean = calibrated × {1, 0.5, 0.25} and heterogeneity SD = calibrated × {0.5, 1, 2}. This allows families where B8 is better, which never occurred in the exploratory data, so it is conservative.
- (b) Resampling of the empirical exploratory per-pair differences, scaled by {1, 0.5, 0.25}.

**Holm-adjusted power at K_I = 10** (scenario a; joint family of four tests):

| Comparison | Effect | Heterogeneity 0.5× | 1× | 2× |
|---|---|---|---|---|
| H1 v2 vs direct | 1.0 | 1.00 | 1.00 | 0.85 |
| H1 | 0.5 | 1.00 | 0.80 | 0.23 |
| H1 | 0.25 | 0.66 | 0.18 | 0.05 |
| H2 v2 vs B8 | 1.0 | 0.96 | 0.60 | 0.16 |
| H2 | 0.5 | 0.36 | 0.11 | 0.03 |
| H2 | 0.25 | 0.05 | 0.02 | 0.01 |

**Scenario b, at K_I = 10:**
- H1 has power ≥ 0.92 for every effect scale, at the strictest Holm rank.
- H2 has power 0.33–0.55 at the exploratory effect, 0.15–0.32 at half of it, and ≤ 0.12 at a quarter of it.
- At K_I = 8, H2's power is 0.07–0.25.

**Interpretation, stated before the data:**
- **H1** (VISTA v2 has fewer silent errors than direct LLM mapping) is adequately powered with 10 independent industrial clusters, unless the effect is far smaller than observed.
- **H2** (VISTA v2 has fewer silent errors than the two-valued validator B8) is **under-powered** even at the optimistic exploratory effect. **A non-significant H2 must not be read as evidence that v2 and B8 are equivalent.** The confidence interval of the difference, the break-even ratio and the completeness cost are reported as the substantive answer.
- Raising power for H2 would need substantially more independent, annotated industrial families than this project can obtain. That number was not simulated. We do not switch to one-sided tests, a larger α, decision-level tests or a smaller multiplicity family to compensate.
