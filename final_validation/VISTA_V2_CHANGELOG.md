# VISTA v2 changelog

**v1 is preserved.** It is the original experimental implementation: git tag `protocol-freeze`, plus the disclosed fixes D10–D12 at tag `original-v1`. v1 remains the default of every function and configuration. Re-running `scripts/evaluate.py --pairs test` reproduces `experiments/processed_outputs/test_decisions.csv` row for row; this was checked after the v2 changes, see §5.

**Selecting v2:**
- process-wide unit parsing: environment variable `VISTA_VERSION=2`;
- engine: `VistaConfig.v2()`;
- evaluation: `VISTA_VERSION=2 python scripts/evaluate.py --v2 ...`. The script refuses to mix the two settings.

**Freeze:** v2 was frozen at git tag `v2-freeze` before any fresh validation data were obtained (see `FROZEN_V2_PROTOCOL.md`).

## 1. Changes in v2 (each was motivated by a defect found post hoc; none is new evidence)
| # | Change | Motivation (where found) | Mechanism |
|---|---|---|---|
| 1 | **Pressure-reference-aware unit parsing** | The v1 parser read `kPa(g)` as gram and `bar(a)` as ampere (held-out B+C, correction round D13.5). | `units.unit_from_text` keeps a trailing `(g)`/`(a)`. `_parse_cached` parses `<unit>(g|a)` as the unit plus a gauge/absolute reference, and only if the base unit is a pressure; otherwise the result is *unknown*, never a guess. `amp`, `amps`, `ampere`, `amperes` → ampere. The reference then feeds the C4 profile. |
| 2 | **Quantity-kind-aware rotational frequency** | Pint reads bare `1/min` as rad/min, giving 13 wrong conversion repairs (D13.4). | v2 does **not** equate reciprocal time with rotational frequency. When a conversion depends on the revolution ↔ 1/time convention (`units.angle_convention_ambiguous`), C3 is UNK, and for quantity targets VISTA abstains. The `rotational_frequency` unit mode of the correction round is **not** part of v2. |
| 3 | **Permutation-invariant alternative repair** | In sequential mode, 6 of 3936 decisions changed when the target order was reversed (D13.6). | Two passes (`order_independent=True`). Outcomes do not depend on target order. Candidate *tie-breaking* by source column order remains. |
| 4 | **Measurement-semantic applicability gate** | v1 harmed generic relational matching (Valentine no-harm failure, D12/D13.7). | `applicability_gate=True`. Only targets with an information-model annotation (category, type, sub-type, statistic) or a documented unit are validated. Other targets pass the proposer's mapping through, and a hallucinated source is still rejected. |

**Unchanged from v1:** constraints C1–C10, profile extraction rules, evidence obligations, repair language and the tolerance (relative 2·10⁻³).

## 2. Extension, frozen with v2 and secondary: evidence-obligation policy
`VistaConfig(obligation_policy=...)` takes one of two values:

| Value | Meaning |
|---|---|
| `"full"` | v1 and v2 primary |
| `"dimensional"` | Only C1–C3 must be SAT. Contextual obligations (C4 pressure reference, C5 aggregation, C6 identifier, C7 temporal) are not required; their *violations* still reject. |

**Investigation (development data only):**
- **Data:** pilot split, 3 models, 189 decisions; `results/v2/dev_policy/`.
- **Pooled B+C dev results:**

  | Policy | Value completeness | Silent error rate |
  |---|---|---|
  | `full` | 0.800 | 0.011 |
  | `dimensional` | 0.822 | 0.016 |

- **Contextual-only abstentions:** of the 4 abstentions caused only by contextual obligations, the LLM was right in 1. The contextual obligations therefore prevented 3 wrong values out of 4.
- **Conclusion:** the evidence does not justify a different default. `dimensional` is retained as a pre-specified **secondary** policy for deployments where a missing value costs relatively more. Fresh results for it are reported as an extension, never as the primary result.
- **No test reference answers were used** to define or select it.

## 3. Precise conditional statements, replacing the earlier soundness wording
Let 𝓛 be the transformation language and conv the conversion oracle: Pint plus VISTA's unit parsing, including its quantity-kind convention.
- **(S1) VIOL on C2, C4–C10.** If the profile components that a constraint reads are correct, a VIOL on it implies that no program in 𝓛 maps the source to the target without changing the modelled dimension (unit dimension, pressure reference, aggregation, identifier scope, temporal role, cardinality, value domain, actual/commanded role).
  - The premise fails for heuristic components:
    - sample-inferred datatypes;
    - "numeric ⇒ quantity" (mitigated in v2 by the gate);
    - "consecutive integers ⇒ local counter";
    - regex cues.
  - Such VIOLs are therefore *evidence*, not proofs.
- **(S2) C1 is heuristic.** A sample-inferred datatype mismatch can be reconciled by `cast`.
- **(S3) C3 is exact for affine maps.**
  - *Affinity:* every program in 𝓛 except `cast` is affine on scalars.
  - *Probes:* the probe set contains ≥ 2 distinct points (1, 10 and 100 are always added).
  - *Disagreement* beyond the tolerance proves τ ≠ conv on the probes.
  - *Agreement* on ≥ 2 distinct points proves that two affine maps coincide, **up to the tolerance**: relative scale errors below 2·10⁻³ are not detected.
  - *Not covered:* `cast` (rounding agrees on integer probes) and non-affine maps.
  - *Oracle relativity:* every C3 statement is relative to conv. A wrong unit parse makes C3 wrong.
- **(S4) Obligations.** An ACCEPT implies that every obligation was SAT, i.e. it rests on positive evidence for those dimensions. It does not imply semantic correctness: dimensionally identical sibling sensors are not distinguished.
- **(S5) Order.** With `order_independent=True`, the set of decisions is invariant under permutation of the target list (tested over all 24 permutations of a 4-target fixture).

## 4. Scoring and metrics changes (all versions; v1 results unchanged unless stated)
- **`evaluation/decomposition.py` (new):**
  - mutually exclusive decision and cell categories with fixed denominators;
  - conventional selective risk (wrong values ÷ written values);
  - no-output rescoring;
  - break-even ratios.
- **`evaluation/metrics.py`:** the reference may list `alternatives` (multiple defensible references) and the status `indeterminate`. Frozen reference files contain neither, so v1/T1 scores are unchanged (verified, §5).
- **Primary scoring rule from now on:** decisions derived from a missing or unparseable LLM response are incorrect. The scoring script had credited them as correct no-matches on targets without a match; see `METRIC_RECONCILIATION_REPORT.md`.

## 5. Verification
- 56 tests pass. New tests cover:
  - metric identities on constructed and real decisions;
  - v2 parsing;
  - v1 parsing unchanged;
  - v2 configuration;
  - obligation policy;
  - multi-reference scoring;
  - break-even functions;
  - the `--v2` guard.
- After all v2 code changes, `scripts/evaluate.py --pairs test` reproduces T1 `test_decisions.csv` exactly. Recorded in `METRIC_RECONCILIATION_REPORT.md` §7.
