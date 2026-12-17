# Fresh synthetic dataset (dataset `S`): manifest

**Status:** SYNTHETIC. These are not industrial data and must never be presented as such.

**Frozen:** tag `fresh-data-freeze`; unchanged in `fresh-data-freeze-r1`. Checksums: `data/fresh/synthetic/CHECKSUMS.sha256`, written by the author agent, and `final_validation/FRESH_DATA_CHECKSUMS.sha256`.

**Author:** a separately briefed agent session with a written read list (`data/fresh/synthetic/INDEPENDENCE.md`).
- It could read the MTConnect XSD and the MTConnect sample-type table.
- It had no access to `src/`, `scripts/`, the existing datasets, references, results or the manuscript.

**Reference:** derived from a simulated latent world, not from any method's output.
- Each source column and target is bound to a latent signal.
- Conversions are composed from affine unit maps plus the gauge/absolute shift (standard atmosphere 101 325 Pa).
- Target values are computed from the unrounded latent signals.

## Content
- **Size:** 12 pairs, 130 decisions, 103 mapped and 27 non-matches (6 with no related source, 21 near misses). 6 decisions need array reduction.
- **Rows:** 15–19 source columns per pair; 3 sample rows and 25 held-out instance rows; seed 20261215. Generation is deterministic: two runs were byte-identical.
- **Families:**
  - rotary screw air compressor, rotary cement kiln, CNC machining-centre spindle, centrifugal water pump;
  - single-screw pipe extruder, fire-tube steam boiler, hydraulic injection moulding machine, induction melting furnace;
  - hydraulic stamping press, vacuum heat-treatment furnace, baghouse dust collector with ID fan, diesel generating set.
- **Stress dimensions (tag counts):**
  - unit handling: scale conversion 48, identity 44, unit spelling 30, offset conversion 8;
  - quantity and reference: sibling of the same dimension 33, pressure reference 21, quantity-kind ambiguity 16;
  - roles and structure: near-miss non-match 21, aggregation 17, identifier 9, set point 9, cardinality 6, temporal 6, valid non-match 6;
  - undocumented semantics 5.
- **Unseen spellings include:** `barg`, `mbar(a)`, `bar(ü)`, `psi rel.`, `MPa(g)`, `in. H₂O`, `mm WC`, `min⁻¹`, `℃`, `kW·h`, `Vol.-%`, `% r.h.`, `mm s⁻¹`, `spm`, and units that are omitted altogether.

## Verification done before freezing
1. **Code review** of `generator/generate.py` and `self_check.py`, both written by the agent:
   - they use only the standard library and numpy;
   - they write only inside `data/fresh/synthetic/`;
   - they make no network or subprocess calls.

   I did not run them. They were run only by their author.
2. **Checksums:** all 29 entries verify.
3. **Injection scan** of the processed files for instruction-like text: clean.
4. **Independent replay with the project's own scoring code** (`gold_transform` and `_safe_apply`): all 2 575 reference cells execute with no error, and none mismatches the latent values.
5. **One edit after delivery:** an absolute personal path in `INDEPENDENCE.md` was replaced. That file is not in the checksummed set.

## Results so far (exploratory, non-LLM proposers only; `results/v2/S_offline/`)
These results use a lexical proposer; the frozen protocol's confirmatory proposer is the LLM.

| Method | Silent error rate | Completeness |
|---|---|---|
| Lexical, no validation | 0.462 | 21.4% |
| B8 (v2) | 0.108 | 47.6% |
| VISTA v1 | 0.038 | 39.8% |
| VISTA v2 | 0.031 | 39.8% |

- **Break-even ratio** for v2 against B8: 1.8 [1.3, 3.0].
- **Per-tag breakdown:** `by_tag.csv`. VISTA's residual silent errors are concentrated in set point, sibling-of-same-dimension and identity decisions.
- **Cupid proposer:** too few proposals for useful conclusions (`cupid/`).

## Limitations
- **Same model family:** the author agent belongs to the same LLM family as the author of VISTA. File isolation does not remove shared priors, such as favourite spellings or what counts as a near miss.
- **Idealised data:** idealised noise, constant barometric pressure, no drift, gaps or encoding errors.
- **Contestable reference choices:**
  - a differential pressure is treated as a non-match for MTConnect PRESSURE;
  - a cumulative kWh meter maps to ELECTRICAL_ENERGY;
  - `statistic` is used for spatial arrays.
- **Undocumented-semantics items** (5) are scored against the latent truth, so abstaining there is reasonable behaviour that is still counted as not correct.
- **Small categories:** temporal 6 and undocumented 5 decisions.
