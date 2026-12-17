# Decision Log
| # | Decision | Rationale |
|---|---|---|
| D1 | Target vocabulary = MTConnect 2.7 DataItem types | Public (Apache-2.0 schema), standard units per type, distinguishes PRESSURE (gauge) vs PRESSURE_ABSOLUTE, statistic (AVERAGE…) and subType (ACTUAL/COMMANDED): authentic semantic distinctions. |
| D2 | Dataset B sources = documentation of 8 public industrial datasets | Real documented units incl. defects ('milibar', '0C', torque in kN); real data instances allow downstream execution. |
| D3 | Three-valued constraints + evidence obligations | Missing metadata must not be read as compatibility (requirement of the brief). |
| D4 | Repairs deterministic only (unit conversion, reduction, unique alternative candidate); no gauge<->absolute repair | Offset to absolute pressure needs an undocumented atmospheric reference. |
| D5 | Dev families = ai4i, hydraulic; all others held-out | Split by schema family (independence unit). |
| D6 | Restricted transformation DSL (identity/reduce/linear/convert/cast) | No execution of LLM code. |
| D7 | Pilot refinements (dev/pilot data only): (a) ignore aggregation cues in sentences describing data generation; (b) no temporal role for attributes with a documented non-time unit; (c) C6 VIOL only on positive evidence of a non-identifier role; (d) alternative repair additionally requires SAT on C10/C4 when the target defines them; (e) generator never emits two identical target elements in one pair; (f) lenient JSON repair of numeric literal fractions (e.g. 1/60) applied uniformly to all LLM outputs; (g) malformed transform ops preserved as explicit __malformed__ markers. | Each fixes a failure observed in the pilot; none uses held-out data. |
| D8 | Baseline thresholds tuned on dev only (lexical 0.42, embedding 0.32, Cupid 0.20). | Fairness: baselines get the same tuning budget/data as VISTA development. |
| D9 | Models: 8 MindRouter models from 7 families (configs/models.yaml); temperature 0; reasoning_effort=low for gpt-oss/qwen3.5. | Diversity without large-scale benchmarking. |

## D10 (2026-12-15, after held-out inference) — Transport-only retry for gateway time-outs
- **Observation:** 26 Command-A-111B requests (21 map, 5 verify) failed with HTTP 504 "Backend attempt exceeded 180s; use streaming or reduce max_tokens". Two more requests (1 map, 1 verify) hit the 300 s client timeout. No other model had transport failures.
- **Decision:** re-issue only the requests whose status was http_error or timeout, using server-sent-event streaming. Model, messages, temperature, max_tokens and cache key are unchanged. Responses the model actually produced, including empty, truncated or unparseable ones, are NOT retried and stay counted as failures.
- **Rationale:** the failure is a property of the serving gateway, not of the model. Counting it would misattribute an infrastructure limit to the model.
- **Disclosure:** the manuscript reports this deviation and the number of affected requests. Sensitivity analysis: all pooled results recomputed without Command-A (results/statistics/sensitivity_without_command_a.csv). The original failure statuses are preserved in experiments/logs/full_manifest.jsonl.

## D11 (2026-12-15) — Frozen parser kept for multi-term arithmetic in JSON
- **Observation:** 12 Llama-3.3-70B mapping responses on held-out C pairs contain multi-term arithmetic inside JSON (e.g. `"offset": 32 * 5/9`). The frozen lenient parser repairs only a single `a/b` or `a*b`, so these responses are unparseable.
- **Decision:** do not change the parser after seeing held-out outputs. The responses count as "no output" for all methods derived from them, as the protocol specifies.
- **Note:** several of these expressions are themselves wrong. One example writes `+32*5/9` where a degF->degC conversion needs `-32*5/9`.

## D12 (2026-12-15, AFTER held-out evaluation) — Post-hoc defect fix: generic target profiling
- **Observation (frozen code):** on Dataset A, the frozen protocol's no-harm check, VISTA over B3 abstains on 760 of 1008 decisions and has accuracy 0.000. The direct LLM scores 0.739. **VISTA failed the no-harm check as frozen.**
- **Root cause:** `extract_target_profile` derived target datatypes only from MTConnect annotations. For relational targets without category or type (every Valentine target), the documented `datatype` was ignored, so C1 was UNK and the C1 obligation could never be met.
- **Fix:** targets without information-model annotations are profiled from their own documentation by the same function used for sources. One code path, plus a regression test.
- **Scope check:** all Dataset B and C targets are MTConnect elements. The fix must leave every B/C decision unchanged, and this is verified below (D12-check).
- **Reporting:** the manuscript reports the frozen Dataset A result as the primary pre-registered outcome and the corrected result as an explicitly post-hoc analysis.
- **D12-check (verified):** fixed vs frozen code on the final cache. All 8 964 Dataset B and all 51 792 Dataset C decision rows are identical; only Dataset A rows change (9 436 of 20 916).
- **Residual harm after the fix (Dataset A, reported, not tuned):** VISTA over B3 has accuracy 0.503 vs 0.821 for B3. Causes: (i) every numeric relational column is profiled as a physical quantity, so the C2/C3 obligations demand unit evidence that Valentine never provides (233 abstentions on correct mappings); (ii) noisy abbreviated names (e.g. `ss_d`) trigger false identifier/dimension violations (about 90 rejections). This is a scope limitation: VISTA assumes measurement-semantic targets. No further changes made.

## D13 (2026-12-15, correction round, AFTER held-out evaluation): post-hoc analyses and extensions (tier T2/T3)
All items are post hoc and listed in research/EVIDENCE_TIERS.md. Every configuration default reproduces T1 decisions exactly; this was verified row by row on all methods shared with test_decisions.csv.
- **D13.1 Count correction to D12.** D12 quoted 760 frozen-code abstentions and a B3 accuracy of 0.739 on Dataset A. These figures came from the evaluation run before the Command-A streaming retry. The final frozen-code file shows **844** abstentions out of 1008, and B3 accuracy is **0.821**. The manuscript uses the final figures. D12 is left as written.
- **D13.2 Baseline ladder.** Full-strength two-valued validators with VISTA's constraints, profiles and repair: B8 treats UNK as pass and is decision-identical to the closed-world ablation; B9 treats UNK as fail. Engine flag `unknown_as_violation`.
- **D13.3 Fixed-denominator metrics.** Value-writing coverage, completeness, missing required values, cells per expected cell, cost-sensitive analysis. The reported "coverage" of 0.852 is decision coverage and includes REJECT and NO_MATCH.
- **D13.4 Unit semantics.** `VISTA_UNIT_SEMANTICS=rotational_frequency` treats 1/min as r/min when exactly one side carries an angle unit (ISO 80000-3). Default `pint`. A flagged alternative abstains in this ambiguous case.
- **D13.5 Unit-parser correction.** `VISTA_PARSER_FIX=1`. The frozen parser read "kPa(g)" as gram, "bar(a)" as ampere and "amps" as atto-metre/second. With the fix, rejections of correct LLM mappings fall from 52 to 4 (B+C).
- **D13.6 Order dependence.** Reversing the target order changes 6 of 3936 decisions. The two-pass `order_independent` mode is permutation-invariant and identical to T1 on the test data.
- **D13.7 Applicability gate.** Validates only targets carrying information-model annotations or a documented unit. Frozen at tag `posthoc-freeze` before 5 fresh Magellan pairs were built (tier T3; non-LLM proposers only; LLM evaluation pending authorisation).
- **D13.8 Disclosures from the AI review.**
  - The first-commit extractor contains cues taken from held-out Dataset B documentation, so B is development-informed, not blind.
  - 33 of the 52 test-only Dataset C unit strings were already in the first-commit parser.
  - The reference for `B_gasturbine/Compressor/Pressure.discharge.avg` is internally inconsistent: the unit is mbar but the rationale says bar. It is **not** changed. A sensitivity run is in results/posthoc/sensitivity_cdp/: VISTA is unchanged, and B3 silent errors go from 0.282 to 0.294. The item is left for human review.

## D14 (2026-12-15, AFTER the v2 freeze, BEFORE any method was run on dataset I or S): fresh validation data
Frozen implementation: tag `v2-freeze` (89ab0d5). Nothing under src/ changed after that tag (verifiable with `git diff v2-freeze -- src/`).
- **D14.1 Dataset I construction choices.** All were made while building schemas. No reference existed and no method had been run.
  - **Kelmarsh turbine (I_03):** uses the 2021 export, because the 2016 export lacks 4 of the 27 selected signals.
  - **Empty columns:** a source column with no value in the export is dropped (all families).
  - **Instance rows:** preferably rows in which at most 10% of the numeric values are zero, so that scale errors are observable. The rule falls back to all complete rows; this happens in I_05, where 26% of instance values are 0.
  - **Production meter:** I_06 was added as a sixth family.
- **D14.2 Inclusion criterion 2 (borderline).** I_04 (grid meter) and I_06 (production meter) have no per-column documentation. Their units appear only in the column headers, e.g. "GMS Power (kW)". They are included, and a **sensitivity analysis excluding I_04 and I_06** is declared now, before any reference or prediction exists.
- **D14.3 Size.** Dataset I has 97 decisions over 6 pairs, slightly below the 100–150 target. Dataset S has 130 decisions over 12 pairs. Neither was enlarged after inspecting results; no results exist.
- **D14.4 Simulated values.** I_05 (LBNL fan coil unit) has public provider documentation but **simulated** values (HVACSIM+). It is reported as such and is never described as plant data.
- **D14.5 Dataset S.**
  - **Author:** an isolated agent with a documented read list (INDEPENDENCE.md). It is from the same LLM family as the VISTA author, which is a disclosed limitation.
  - **Checks:** its code was reviewed by me before freezing: stdlib and numpy only, writes only to data/fresh/synthetic. Checksums verified. The injection scan was clean.
  - **Independent replay:** the reference was replayed with the project's scoring code (2,575 cells, 0 errors, 0 mismatches against the latent values).
  - **Edits:** one edit after delivery, replacing an absolute personal path in INDEPENDENCE.md with "(the repository root)". This file is outside the checksummed set.
- **D14.6 Annotation of I.** The package is blinded and contains no AI pre-fill. No reference for I exists until two human annotators and an adjudicator complete `scripts/import_fresh_annotations.py`.
- **D14.7 Builder defect fixed before any use of I.** `build_fresh_industrial.py` stripped the trailing parenthesis before looking up Kelmarsh signal titles. As a result, `Power factor (cosphi)` (I_03) lost its documented description. The lookup now tries the full title first.
  - Only I_03.json changed; the rebuild is otherwise byte-identical.
  - The annotation package and checksums were rebuilt, and the data re-frozen as tag `fresh-data-freeze-r1`.
  - No method had been run and no annotation existed.
  - The provider's own inconsistency (`Power` documented in kWh, header in kW) is kept as found.

## D15 (2026-12-15, final validation round): metric definitions and minimal manuscript corrections
- **D15.1 Selective risk.** The pre-registered definition (silent errors ÷ committed decisions) is replaced in all tables by the conventional one (wrong values ÷ values written). The old value is kept as `silent_per_committed`, and the change is disclosed in Section 5 of the manuscript. No decision changed. Pre-change outputs are archived in `archive/pre_metric_fix_20261215/`.
- **D15.2 Cell outcomes.** The manuscript now partitions expected cells into correct, wrong and missing (they sum to 1) and reports spurious cells separately. The earlier "wrong per expected cell" figure mixed populations (METRIC_RECONCILIATION_REPORT §1).
- **D15.3 Added and labelled results.** The manuscript now reports matched-coverage results (T2), no-output scoring (construct validity), v2 exploratory results on B/C (V2-EXP) and the dataset S non-LLM results (S-EXP), each labelled as such.
- **D15.4 Related work.** "None executes the implied value transformation against held-out instances" contradicted our own matrix entry for Steiner & Bizer 2026, so the sentence was corrected (FINAL_NOVELTY_ASSESSMENT §1).
- **D15.5 Page limit.** To stay at 25 pages, duplicated sentences in the Discussion and Limitations were removed or shortened. One set of figures is no longer in the text: the parser-only correction (silent errors and accuracy). They remain in results/posthoc/ and in the archived numbers. Results still reports the combined correction. Declaration placeholders were shortened.
- **D15.6 Open design flaw.** With 6 families, the frozen Holm rule makes the dataset-I hypotheses unattainable. This is recorded as researcher decision A1 and not changed unilaterally.

## D16 (2026-12-15): protocol amendment 1 (decision A1, approved by the researcher)
**Document:** `final_validation/AMENDED_CONFIRMATORY_PROTOCOL.md`. Written and committed before any new family was acquired and before any I annotation or prediction existed. The original protocol is archived in `archive/protocol_v2_original_20261215/`.
- **Clusters:** a cluster is an independence group, so the three Kelmarsh pairs form one cluster.
- **Sample size:** K_I is fixed at 10 independent clusters, which requires 6 new families rather than the 4 in the approval text.
- **Analysis code:** `confirmatory_v2.py` gained `--clusters`. Without the flag its output is identical, and it adds equal-weight sensitivity p-values.
- **Power:** stated in `STATISTICAL_POWER_AND_RESOLUTION_REPORT.md`. H2 is under-powered.
- **Unchanged:** the hypotheses, α, the two-sided test and the Holm family.

## D16.1 (2026-12-15): dataset I expanded to 10 independent clusters (after tag amendment-1)
- **New families:** I_07 (Petrobras 3W), I_08 (Cranfield PRONTO), I_09 (HAI 21.03, boiler P1), I_10 (enercity PreDist), I_11 (CFAA UPV/EHU CNC) and I_12 (Soliterm solar process heat).
- **Totals:** 179 decisions over 12 pairs, which form 10 clusters.
- **Build:** the families were built with the unchanged builder rules. I_01–I_06 are byte-identical.
- **Exclusions:** the excluded candidates and the reasons are listed in `EXPANDED_DATASET_I_MANIFEST.md`.
- **Workbooks:**
  - blinded annotation workbooks for I (179 items) and B (70 items), two annotator copies each, plus adjudication templates;
  - the instructions were made neutral, removing the sentence saying that some targets were "designed" as traps;
  - the 97-item package is superseded and renamed.
- **Agreement measures** (`import_fresh_annotations.py`), defined before any annotation exists:
  - correspondence, transformation and semantic attributes;
  - raw agreement, Cohen's κ (quadratic-weighted for confidence), Gwet's AC1, and a pair-bootstrap CI;
  - reported before adjudication.
- **Dataset B:** the human reference is written to a new file. The AI-prepared `dataset_b_gold.json` is kept unchanged.
- **Reconstruction:** a raw-download script with raw checksums lets the share-alike and uncertain-licence families be rebuilt rather than redistributed.
- **No method or LLM** was run on any I pair.

## D16.2 (2026-12-15): manuscript, budget and compliance (amendment 1, tasks 4–6)
**Manuscript:**
- The C3 soundness claim was corrected: exact affine equivalence is distinguished from approximate numerical agreement within tolerance.
- The metric decomposition, cost and unexpected writes are now defined consistently with the code.
- The page-13 selective risk was a mislabelled comparison and is fixed using the matched-coverage values that already existed.
- The limitations cut in D15.5 were restored.
- The JIIS 25-page limit was verified, and the manuscript was kept at 25 pages by moving two figures to Online Resource 1.
- An AI-use paragraph was added to the Methods, as JIIS requires.
- The ethics statement was replaced by a placeholder pending the institutional determination.
- All 91 references were checked against Crossref, DataCite, arXiv and publisher pages. None was fabricated; ISO 80000-3 still needs a manual check.

**Inference:**
- Budget: 144 logical requests.
- The dataset-I guard now also requires a complete reference, the agreement report and an unchanged dataset I.

**Compliance:**
- Licences were checked, and a raw-download/reconstruction script with checksums was added.
- Drafts were added for the ethics checklist and the declarations (placeholders only).
