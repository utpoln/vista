# VISTA: Validation of Industrial Schemas for Trustworthy AI

**Evidence-aware semantic validation of LLM-generated schema mappings for risk-sensitive industrial data integration.**

VISTA is a deterministic validation layer. It sits between any schema-mapping proposer (an LLM, an embedding matcher or a lexical matcher) and an industrial data pipeline. It checks each proposed mapping against typed measurement-semantic constraints with three-valued outcomes. It requires target-specific evidence before it writes a value, and it applies only bounded, auditable repairs. Otherwise it rejects or abstains, with a reason.

This repository holds the research implementation (**VISTA v2**, frozen at the git tag `v2-freeze` of the research repository) and the material accompanying the manuscript:

> K. Naha. *VISTA: Constraint-Guided Semantic Validation of LLM-Generated Schema Mappings for Trustworthy Industrial Data Integration.* Manuscript prepared for submission to the *Journal of Intelligent Information Systems* (not yet published).

> **Status:** research prototype. VISTA has not been deployed in an industrial system. Licensing of the original code is pending; see [Licensing](#19-licensing).

---

## 1. Overview

LLMs can propose schema mappings that are correct at the level of correspondences but still write wrong values. Typical cases:
- a Kelvin column written into a Celsius element without the offset;
- gauge pressure written as absolute pressure;
- a per-cycle mean written as an instantaneous sample;
- a set point written as an actual value;
- a row counter written as a part identifier.

These are *silent* errors: the names match and the numbers look plausible.

VISTA targets these errors. For each proposed mapping (source column, transformation program) it:
1. extracts semantic profiles of the source and target elements from the visible documentation;
2. evaluates ten typed constraints with the truth values `SAT`, `VIOL` and `UNK` (`NA` marks a constraint that does not apply);
3. requires the target's *evidence obligations* to be `SAT`, not merely "not violated";
4. tries bounded repairs: unit conversion, array reduction, or a unique admissible alternative source;
5. outputs `ACCEPT`, `ACCEPT_REPAIRED`, `REJECT`, `ABSTAIN` (naming the unmet obligation) or `NO_MATCH`.

VISTA never calls an LLM and never executes model-generated code. Mapping programs use a five-operation language that VISTA interprets.

## 2. Research motivation

In industrial integration, a missing value is usually cheaper than a wrong one. A wrong value propagates silently into analytics, control or reporting, whereas an abstention can be routed to a domain expert. VISTA trades completeness for fewer silently wrong values. The evaluation measures that trade-off explicitly; it does not hide it.

## 3. Architecture

```
 source schema + docs ─┐                                  ┌─► ACCEPT / ACCEPT_REPAIRED (value written)
                       ├─► proposer (LLM, matcher) ─► VISTA├─► REJECT   (with violated constraint)
 target model (MTConnect)┘   proposal: source + τ          ├─► ABSTAIN  (with unmet evidence obligation)
                                                          └─► NO_MATCH
 VISTA = semantic profiles → 10 typed constraints (SAT/VIOL/UNK, NA) → evidence obligations → bounded repair → decision
```

Main modules (`src/vista/`):

| Module | Role |
|---|---|
| `metadata.py`, `schema.py` | schema model and semantic profile extraction |
| `units.py` | unit parsing and dimensional analysis (Pint) |
| `transform.py` | transformation language and interpreter |
| `validation/constraints.py` | the ten constraints |
| `validation/engine.py` | obligations, decision function, VISTA v1 and v2 configurations |
| `repair/repair.py` | conversion and alternative repair |
| `matching/baselines.py` | baselines (exact, lexical, embedding, Cupid; two-valued validators B8/B9) |
| `evaluation/` | transformation-aware metrics |
| `inference/` | cached client for an OpenAI-compatible endpoint (used only for new inference runs) |

## 4. Main technical contributions

None of the individual ingredients is new: three-valued logic with unknown values, units-of-measure checking, constraint-based mapping verification and abstention are all established. The contribution is their combination for *executable* LLM-generated mappings to industrial information models, together with its prospective test:
- a formal model of three-valued semantic validation with typed constraints, evidence obligations, a decision function and conditional guarantees with stated limits;
- an implementation with bounded repair and a restricted, interpreted transformation language that wraps any proposer;
- an evaluation protocol that scores *executed* mappings on held-out instance rows (transformation-aware correctness, silent error rate, selective risk, completeness) with cluster-aware statistics;
- a prospectively specified confirmatory evaluation on unseen industrial and synthetic data.

## 5. Installation

Requires Python ≥ 3.10; tested with Python 3.12.

```bash
git clone https://github.com/utpoln/vista.git
cd vista
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"          # add ",baselines" for the Valentine/Cupid baselines
.venv/bin/pytest -q
```

`requirements.txt` lists the exact versions used for the reported results.

## 6. Quick start

`examples/quickstart.py` runs offline on the AI4I 2020 schema (Dataset B):

```python
import os; os.environ["VISTA_VERSION"] = "2"   # v2 unit parser; set before importing vista
from vista.schema import Schema, Mapping, Transform
from vista.validation.engine import Vista, VistaConfig

v = Vista(Schema.from_dict(pair["source"]), Schema.from_dict(pair["target"]), VistaConfig.v2())
d = v.decide(Mapping(target="Process/Temperature", source="Process temperature",
                     transform=Transform.from_any({"op": "identity"})))
print(d.outcome, d.final_transform, d.repair)
```

```text
$ python examples/quickstart.py
'Process temperature'  [identity]               -> ACCEPT_REPAIRED  convert kelvin->degC   repair=conversion
'Process temperature'  [convert K->degC]        -> ACCEPT
'Room temperature'     [identity]               -> REJECT  (hallucinated source; alternative ambiguous: 2 candidates)
```

VISTA v2 = `VistaConfig.v2()` **and** `VISTA_VERSION=2`; the environment variable selects the corrected unit parser process-wide. The default `VistaConfig()` without the variable is VISTA v1. The script also prints every constraint outcome. For example, `C5_aggregation` is `UNK` because the source aggregation is undocumented; C5 is not an obligation for this instantaneous target, so it does not block.

## 7. Semantic constraints

| | Constraint | `VIOL` when (on faithful profiles) |
|---|---|---|
| C1 | datatype | source and target datatypes are irreconcilable (heuristic: inferred from samples) |
| C2 | dimension | physical dimensions differ |
| C3 | conversion | the numeric part of τ differs from the unit oracle on probe values (tolerance 0.2 %), or τ is malformed |
| C4 | pressure reference | gauge vs absolute mismatch |
| C5 | aggregation | statistic after reduction differs from the target statistic |
| C6 | identifier | identifier role, entity or scope incompatible |
| C7 | temporal | temporal role differs (e.g. event vs processing time) |
| C8 | cardinality | array populates a scalar without a reduction (or vice versa) |
| C9 | domain | transformed samples outside the target domain |
| C10 | set point | actual vs commanded role mismatch |

Evidence obligations:
- C1 applies to every target.
- Quantity targets add C2 and C3, plus C4 if the target has a pressure reference and C5 if the target statistic is not instantaneous.
- Identifier targets add C6; timestamp targets add C7.
- An obligation is unmet if and only if it is `UNK`.

## 8. Supported transformations

A program τ is a sequence of operations applied left to right:

| Operation | Meaning |
|---|---|
| `identity` | copy |
| `linear(a, b)` | a·x + b |
| `convert(u → u')` | unit conversion via Pint and VISTA's unit vocabulary |
| `reduce(f)` | array → scalar, f ∈ {mean, max, min, sum, median, rms, first, last} |
| `cast(k)` | integer (by rounding), float or string |

Conversion repair builds `convert ∘ reduce`: the reduction is applied first. Gauge↔absolute conversions are never repaired.

## 9. Repository structure

```
src/vista/          implementation (frozen v2 code)
configs/, prompts/  model list, inference parameters, prompts (frozen)
tests/              unit and regression tests
examples/           quick-start example
scripts/            dataset acquisition/reconstruction, evaluation, inference, figure/table generation
analysis/           statistical analyses (confirmatory_v2.py = frozen confirmatory analysis)
data/               processed datasets, references, manifests, licences (see DATA_AVAILABILITY.md)
results/            aggregate results (summaries, tests, CIs, per-cluster counts, figures, tables)
final_validation/   frozen protocol, amendments, dataset manifests, checksums, statistical reports
experiments/        frozen development-study protocol and checksums
```

## 10. Experimental datasets

| Dataset | Content | Role |
|---|---|---|
| A | 6 Valentine benchmark pairs (+5 fresh) | development; no-harm check on generic relational matching |
| B | 8 public industrial datasets mapped to MTConnect 2.7 (UCI, NASA C-MAPSS) | development |
| C | synthetic stress tests, 12 semantic categories | development |
| **I** | **12 unseen public industrial schema pairs, 10 independent clusters, mapped to MTConnect 2.7** | **confirmatory** |
| **S** | **independently authored synthetic pairs** | **confirmatory** |

Dataset I sources: SKAB, CIRA pump, Kelmarsh wind farm (3 pairs, one cluster), LBNL FDD (simulated), Petrobras 3W, Cranfield PRONTO, HAI 21.03, PreDist, CFAA machine tool and Soliterm. Provenance and licences are in `final_validation/EXPANDED_DATASET_I_MANIFEST.md` and `THIRD_PARTY_NOTICES.md`.

The Dataset I references were derived from provider documentation under pre-specified rules by the AI research assistant that built VISTA, and spot-checked by the author. **They are not independently annotated, expert-validated or adjudicated.**

## 11. Evaluation methodology

- Mappings are scored by **executing** them on held-out instance rows.
- **Silent error rate:** wrong values written ÷ decisions.
- **Completeness:** correct values ÷ decisions whose reference requires a value.
- Units of inference are independent **clusters** (schema-pair families).
- Primary tests: an exact two-sided cluster sign-flip test on wrong-value counts, with Holm adjustment over four tests.
- Confidence intervals: 95 % cluster-bootstrap percentile intervals (10 000 resamples).
- The protocol, code, hypotheses and analysis were frozen **internally** (dated, checksummed documents and git tags) before the confirmatory data were built. They were **not** deposited in a public registry, so the study is *prospectively specified*, not publicly preregistered.
- Three open-weight LLM proposers (gpt-oss-120b, Mistral-Small-22B, Llama-3.1-8B), temperature 0, single run.

## 12. Main confirmatory results

Models pooled. Tier-2 (documentation-determined) decisions: Dataset I 115 per model, Dataset S 130 per model.

| Metric | Direct LLM | B8 (two-valued validator, same constraints + repair) | VISTA v2 |
|---|---:|---:|---:|
| Industrial silent error rate | 0.238 | 0.072 | 0.017 |
| Synthetic silent error rate | 0.272 | 0.069 | 0.018 |
| Industrial completeness | 0.647 | 0.755 | 0.550 |
| Synthetic completeness | 0.728 | 0.741 | 0.641 |

| Hypothesis | Δ silent (VISTA v2 − comparator) | 95 % CI | p (Holm) | Outcome |
|---|---:|---|---:|---|
| H1-I: VISTA v2 vs direct LLM, industrial | −0.220 | [−0.290, −0.167] | 0.0059 | supported |
| H2-I: VISTA v2 vs B8, industrial | −0.055 | [−0.100, −0.022] | 0.0625 | **not supported (inconclusive)** |
| H1-S: VISTA v2 vs direct LLM, synthetic | −0.254 | [−0.302, −0.209] | 0.0020 | supported |
| H2-S: VISTA v2 vs B8, synthetic | −0.051 | [−0.079, −0.025] | 0.0156 | supported |

How to read these results:
- **The industrial comparison with B8 is statistically inconclusive.** VISTA v2 wrote fewer wrong values than B8 in all five clusters where the two differed. With only five non-zero clusters, however, the exact test has 32 effective sign configurations, and its smallest attainable p is 0.0625. This neither shows equivalence nor superiority.
- **B8 is a strong competitor.** Most of the reduction comes from the typed constraints themselves; on industrial data B8 also *raised* completeness relative to direct mapping.
- **VISTA v2 loses completeness and accuracy relative to B8.**
- Under a simplified linear cost model, VISTA v2 is estimated to be preferable to B8 only when a wrong value costs roughly three times as much as a missing one or more. The break-even estimates are 3.11 [1.24, 8.11] on I and 2.35 [1.64, 4.22] on S. These are sample estimates, not universal thresholds, and the cost of resolving abstentions was not measured.
- **VISTA is not a general-purpose schema matcher and is not universally superior to other validators.** In the development study it failed a no-harm check on generic relational matching (Valentine).

Result files: `results/v2/confirmatory_IS/` and `results/final/`.

## 13. Reproduction

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md). In short, there are three levels:
1. **Public, exact:** recompute the four confirmatory hypothesis tests from the published cluster-level counts:
   `python analysis/tests_from_cluster_counts.py`. This reproduces the p-values and Holm adjustments exactly.
2. **Public, re-run:** rebuild datasets and run the full pipeline with **newly generated** model responses through an OpenAI-compatible endpoint. Results need not match the original ones exactly.
3. **Exact offline reproduction from the original cached responses.** This needs the local reproducibility artifact, which contains the MindRouter response cache and is **not** publicly redistributed (see below).

## 14. Known limitations

See [LIMITATIONS.md](LIMITATIONS.md). In brief:
- The guarantees are conditional on faithful profile extraction and an adequate unit oracle.
- C3 checks approximate numerical agreement on probe values, not equivalence; logarithmic units (dB) are not handled correctly.
- Reductions are checked only by kind.
- Acceptance means *compatibility on the modelled dimensions*, not semantic correctness.
- The industrial references are documentation-derived by an AI assistant.
- There are only ten industrial clusters.

## 15. Data and model-output availability

See [DATA_AVAILABILITY.md](DATA_AVAILABILITY.md).
- **Public here:** code, synthetic datasets, processed industrial pairs from sources licensed for redistribution (with attribution), documentation-derived references for those pairs, manifests, checksums, protocols and aggregate results.
- **Not public:**
  - raw cached LLM responses and decision-level model outputs, pending clarification of redistribution permissions for MindRouter outputs;
  - full third-party raw data, which acquisition scripts re-fetch;
  - three Dataset I pairs (I_01, I_09, I_12) with unresolved redistribution terms, for which reconstruction scripts and checksums are provided.

## 16. Citation

See [CITATION.cff](CITATION.cff). The manuscript is unpublished; no DOI exists yet. Please cite the repository and, once published, the article.

## 17. Author and contact

Kallol Naha, Department of Computer Science, University of Idaho, Moscow, Idaho, USA. naha7197@vandals.uidaho.edu

## 18. MindRouter acknowledgment

All LLM inference was conducted through **MindRouter**, an open-source institutional LLM inference gateway developed at the University of Idaho (<https://mindrouter.ai>). The author gratefully acknowledges the University of Idaho for providing access to the MindRouter inference infrastructure. This access was computing infrastructure, not research funding, and MindRouter's providers did not review or endorse these findings.

> Sheneman, L. (2026). MindRouter: Open-source LLM inference gateway for institutional AI sovereignty. In *Proceedings of the Practice and Experience in Advanced Research Computing 2026: Resilient Roots + Empowered Communities* (PEARC '26), pp. 54:1–54:4. Association for Computing Machinery. https://doi.org/10.1145/3785462.3815861

## 19. Licensing

- **Original VISTA code and documentation:** no licence has been granted yet. The licence is pending the author's confirmation that no institutional intellectual-property restriction applies; see [LICENSING_STATUS.md](LICENSING_STATUS.md). Until a licence file is added, default copyright applies: you may view and fork the code on GitHub, but no other rights are granted.
- **Third-party material:** this includes derived dataset files and the MTConnect XSDs. It stays under its own licences (CC BY 4.0, Apache-2.0, U.S. Government work) as listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Any future VISTA software licence will not apply to it.
