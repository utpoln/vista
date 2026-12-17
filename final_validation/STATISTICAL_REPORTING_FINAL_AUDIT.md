# Statistical reporting: final audit (2026-12-16)

**Implementation audited:** `analysis/confirmatory_v2.py`. It matches `AMENDMENT_1_CHECKSUMS.sha256` and was unchanged in this revision.
**Outputs audited:** `results/v2/confirmatory_IS/`. They were re-produced byte-identically from the reproducibility artifact on 2026-12-16 using cached responses only, with no model calls (see section 5).

## 1. Test as implemented, and as now described (main text Section 5.4, "Test statistic and assumptions")

| Element | Implementation | Manuscript wording |
|---|---|---|
| Unit | Independent cluster. Dataset I has 10 clusters: the three Kelmarsh pairs I_03/I_04/I_06 form one cluster by Amendment 1 (`data/fresh/industrial/clusters.json`). Dataset S has 12 clusters. | Stated; Kelmarsh "form one cluster". |
| Per-cluster quantity | d_k = (wrong values written by A) − (by B) in cluster k, models pooled. This is decision-weighted: count differences. | Stated. |
| Statistic | T = \|Σ_k d_k\| | Stated. |
| Null distribution | All 2^K sign vectors, enumerated exactly (K ≤ 16; otherwise 20 000 random draws, not used here). p = share of sign vectors with \|Σ s_k d_k\| ≥ T − 1e-12. Two-sided. | Stated. |
| Assumption | Under H0 the cluster differences are independent and symmetric about zero (sign-exchangeable). | Stated. |
| Ties / zeros | Clusters with d_k = 0 contribute nothing. With K' non-zero clusters there are 2^{K'} effective sign configurations. | **Changed** from "32 distinct values of the null distribution" to "32 effective sign configurations" (H2-I: K' = 5, p = 2/32 = 0.0625). |
| Weighting variant | The equal-weight variant (cluster rate differences) gives identical p for all four tests (`p_perm_equal_weight` column). | Stated. |
| Multiplicity | Holm step-down with a running maximum over exactly four tests (H1-I, H2-I, H1-S, H2-S). | Stated; "All other comparisons are descriptive and unadjusted." |
| Intervals | Cluster bootstrap with B = 10 000 and seed 20261215. The resampling index matrix is shared across methods, so differences are paired. Percentile intervals (lower/higher quantile methods). A resample with denominator 0 gives NaN and is discarded. | Stated, including empty-denominator handling. |
| Decision criterion | The Holm-adjusted permutation p < 0.05. The bootstrap interval is descriptive. | Stated (H2-I: "the bootstrap interval excludes zero, but it is not the decision criterion"). |

## 2. Frozen results (verified against `primary_hypotheses.csv`)

| Test | Δ silent | 95% CI | p | p_Holm | Outcome |
|---|---|---|---|---|---|
| H1-I (v2 vs direct) | −0.220 | [−0.290, −0.167] | 0.0020 | 0.0059 | supported |
| H2-I (v2 vs B8) | −0.055 | [−0.100, −0.022] | 0.0625 | 0.0625 | **not supported (inconclusive)** |
| H1-S | −0.254 | [−0.302, −0.209] | 0.0005 | 0.0020 | supported |
| H2-S | −0.051 | [−0.079, −0.025] | 0.0078 | 0.0156 | supported |

Every number printed in the manuscript comes from macros generated from these files (`numbers_final.tex`). A text extraction of the PDF was spot-checked for the 14 key values, which all match.

## 3. Reporting corrections made

1. **"Pre-registered" → "prospectively specified".** No public registry record exists. The protocol was frozen internally as dated, checksummed documents and git tags: `v2-freeze` 89ab0d5, `fresh-data-freeze-r2` 05bb0d4, `amendment-1` 3a76415. Amendment 2 is a recorded, researcher-adopted deviation made before inference. The manuscript, Online Resource 1 and the cover letter now say this explicitly. The chronology (development → freeze → data → amendments → single inference run → analysis) is preserved in Section 5.1.
2. **H2-I wording.** The result is "Not supported; inconclusive; neither equivalence nor superiority". No sentence in the abstract, introduction, results, discussion or conclusion says or implies that H2 was confirmed on industrial data. The development-summary sentence "which confirmed its direction on unseen data" was replaced by "which supported it on synthetic but not on industrial data".
3. **Resolution limit.** "Cannot detect a difference" was replaced by "cannot reach p < 0.05 unless at least six clusters differ". With five non-zero clusters the minimum p is 2/32 = 0.0625; with six it is 2/64 = 0.031. The limit was anticipated in the frozen protocol (line 70) and in the power report.
4. **Confirmatory vs descriptive.** Only the four Holm-adjusted tests are confirmatory. Completeness, accuracy, missing rate, selective risk, per-model results, break-even ratios and the B8/direct comparison are labelled descriptive and unadjusted. The secondary analysis without the three withheld NO_MATCH items is labelled pre-specified secondary.
5. **Cost model.** Break-even ratios are described as estimates under a simplified linear cost model, not universal thresholds. Their wide intervals are emphasised (I vs B8: 3.11 [1.24, 8.11]). The cost of resolving abstentions and downstream consequences were not measured. The "VISTA v2 is cheaper than B8 by −0.380" phrasing was replaced by "the expected-cost difference VISTA v2 minus B8 is −0.380 [−0.759, −0.048]".
6. **Development study.** The 149 unparseable B+C decisions are attributed to the development study, where they were scored as no-match proposals as frozen at the time. The confirmatory protocol scores them as no output. The synthetic self-verification parse failure affects only B4, which is not in any primary comparison.
7. **Completeness loss.** It was predicted in advance (FROZEN_V2_PROTOCOL.md line 80) and is reported as an outcome, together with the lower accuracy relative to B8.

## 4. Remaining statistical limitations (stated in the manuscript)

- Ten industrial clusters (the three Kelmarsh pairs form one cluster); models are pooled and are not independent replications.
- A single run at temperature 0; decoding was not fully deterministic.
- The references are documentation-derived by the AI assistant that built VISTA. They are not independently annotated and no agreement statistic exists.

## 5. Reproduction check (2026-12-16)

The command sequence is the `evaluate` step (v1 `--posthoc` and v2 `--v2`, `--no-embedding`, three models) followed by `confirmatory_v2.py --clusters data/fresh/industrial/clusters.json`. It was run inside the unpacked `VISTA_Reproducibility_Artifact.zip`, importing the artifact's own `src`. The logs contain no request or cache-miss lines, and 2 failures were logged: the two unparseable responses reported in the paper. `primary_hypotheses.csv`, `summary.csv`, `break_even.csv`, `costs.csv` and `paired.csv` are **byte-identical** to `results/v2/confirmatory_IS/`.
