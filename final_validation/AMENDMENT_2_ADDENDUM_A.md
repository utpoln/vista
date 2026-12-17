# Amendment 2, Addendum A: NO_MATCH absence classes and pre-specified sensitivity analysis

**Date:** 2026-12-15.

**Status:** part of the **proposed** Amendment 2. It takes effect only together with the researcher's signed adoption record, and is committed **before any inference** on Dataset I or S.

**Basis:** the researcher's decision of 2026-12-15 to retain the three deliberately withheld NO_MATCH cases, because the mapping task is defined relative to the supplied source schema.

**Unchanged:**
- the frozen reference JSON;
- the evidence matrix;
- Dataset I and S;
- VISTA v2, the prompts and the settings;
- hypotheses, α, test and the Holm family.

## 1. Absence classes
`NO_MATCH_ABSENCE_CLASSES.csv` covers all 32 Tier 2 NO_MATCH references. It is built by `scripts/objective_reference/build_absence_classes.py` from the per-column evidence in `MISSING_REFERENCE_EVIDENCE_AUDIT.md` and a check of the provider's full data files.

| Class | n | Definition |
|---|---|---|
| naturally absent | 22 | No column of the provider's file or documentation supplies the target |
| documented but empty | 7 | A documented provider variable exists but has no values in the file used. It was removed by the empty-column rule fixed before any method ran: I_04 `Meter/PowerFactor`, `Meter/AccumulatedTime`; I_06 `Meter/AccumulatedTime`; I_07 four choke and service-pump targets |
| deliberately withheld | 3 | A **populated** provider column that would satisfy the target was not included in the source schema by the dataset builder (the AI assistant): I_03 `Turbine/Wattage.max` (`Power, Maximum (kW)`, 26,009 values); I_03 `Rotor/RotaryVelocity.max` (`Rotor speed, Max (RPM)`, 26,009); I_06 `PhaseC/AmperageAC` (`GMS Current L3 (A)`, 267,653) |

**Definition used for every NO_MATCH reference:** the mapping task is defined relative to the **supplied source schema**. NO_MATCH means that no supplied column supplies the target value.

## 2. Primary analysis
**The three deliberately withheld cases stay in the primary confirmatory set:** 122 decisions, 10 clusters, with all Amendment 1 and Amendment 2 rules unchanged.

## 3. Pre-specified secondary sensitivity analysis (S-W)
**Data:** the primary decision files without the 3 withheld items (119 decisions). They are all in the Kelmarsh cluster, so K_I stays 10.

**Procedure:**
- the same four-test family and Holm adjustment;
- I tests recomputed on the reduced set, S tests unchanged;
- the same metrics and cluster bootstrap.

**Implementation:** `scripts/run_final_validation.sh analyze I,S`. When the adoption record exists, it runs this analysis automatically into `results/v2/confirmatory_IS_SECONDARY_sens_noWithheld/`.

**Material change (defined now, before any data):** S-W changes the conclusions **materially** if, for H1-I or H2-I, either:
- (a) Holm-adjusted support (adjusted p < 0.05 with the effect favouring VISTA) differs from the primary analysis; or
- (b) the sign of the estimated difference in silent-error rate differs from the primary analysis.

**Also reported, but not a criterion:** the change in point estimates and cluster-bootstrap intervals for silent-error rate, selective risk, value-writing coverage and correct-value completeness.

**Reporting:**
- S-W is reported as **secondary**, next to the primary result, and never in its place.
- If S-W is material, the manuscript says so in the Results and the Limitations.
- S-W is not used to choose between analyses.

## 4. Disclosures fixed for the manuscript and the reports
1. **Absence classes.** NO_MATCH items are defined relative to the supplied schema. Three of the 32 are deliberately withheld attributes and 7 are documented but empty. Both counts are stated.
2. **SKAB assumption.** I_01 `Motor/Temperature` relies on reading the README's "engine body" as the testbed's electric motor. This is supported by the provider's testbed legend (the electric motor is the only drive) and photograph. The link from the column to thermocouple 11 is an inference, not a provider statement (`RESEARCHER_SPOTCHECK_EVIDENCE.md`, Part B).
3. **Evidence citations.** The 28 NO_MATCH references with empty `evidence_citation` fields are documented in `MISSING_REFERENCE_EVIDENCE_AUDIT.md`, to be cited in the supplementary material. The frozen reference JSON is kept as is.
4. **Wording.** The references are documentation-derived and prepared by the AI research assistant under pre-specified rules. They are **not** independently annotated, expert-validated or adjudicated.
5. **The `_incl_indeterminate` outputs** are not reported under Amendment 2. Tier 3 items carry no reference.

## 5. Conditions before execution (unchanged)
- Researcher spot-check completed, with the pre-set threshold applied. Note: the decision to retain the withheld cases does not decide how I_06 `PhaseC/AmperageAC` is answered in the spot-check.
- Signed `AMENDMENT_2_ADOPTION.md`.
- Written MindRouter authorisation for 144 requests.
- `VISTA_INFERENCE_AUTHORIZED=yes`, set by the researcher.

**Status on 2026-12-15:** none of these is satisfied.
