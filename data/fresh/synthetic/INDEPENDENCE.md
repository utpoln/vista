# INDEPENDENCE — fresh synthetic schema-mapping benchmark (dataset "S")

## How independence was established

The benchmark was written by a separately briefed agent that was given strict read isolation inside the
project root (the repository root).

### Files read inside the project (complete list)

| path | what was read |
|---|---|
| `data/processed/mtconnect_sample_types.csv` | whole table (type, default units, definition); also read at run time by `generate.py` (target descriptions) and `self_check.py` (type/unit check) |
| `data/raw/mtconnect/MTConnectDevices_2.7.xsd` | grep/sed for the enumerations `DataItemEnumEnum` (types), `DataItemSubEnumEnum` (subTypes), `DataItemStatisticsEnum`, `UnitsEnum`, and the documentation text of a few EVENT types (PART_UNIQUE_ID, PART_INDEX, PROGRAM, CYCLE_COUNT, ACTIVATION_COUNT, USER, PROCESS_OCCURRENCE_ID, CLOCK_TIME, PART_COUNT, OPERATOR_ID); also parsed at run time by both scripts |
| `data/raw/mtconnect/MTConnectStreams_2.7.xsd` | only its file size/existence (`ls -la`); content not needed |
| `data/fresh/synthetic/**` | only files created by this work |

The only directory listing performed was `ls data/fresh/synthetic` (which did not yet exist) and `ls` of
the two XSD paths above.

### Forbidden paths

I did **not** open, list, grep or import anything under `src/`, `scripts/`, `tests/`, `analysis/`,
`data/synthetic/`, `data/ground_truth/`, `data/processed/dataset_*`, `manuscript/`, `audits/`, `results/`,
`experiments/`, `research/`, `final_validation/`, `release/`, `archive/` or `artifact/`, nor any other
project file beyond the table above. No project Python package was imported (scripts run with
`python -I`, importing only the standard library and numpy). No validator, matcher or LLM was run on
the generated data.

### Web sources

None were fetched. Conversion factors come from the author's knowledge of public standards, cited in
code comments in `generator/generate.py`:
- BIPM, *The International System of Units (SI Brochure)*, 9th ed. (2019): kelvin/Celsius relation, standard atmosphere 101 325 Pa.
- NIST SP 811 (2008), *Guide for the Use of the SI*, Appendix B.8: psi (= 0.45359237 kg x 9.80665 m/s2 / 0.0254^2 m2), conventional inch of water 249.08891 Pa, conventional mm of water 9.80665 Pa, torr = 101325/760 Pa, mechanical horsepower (550 ft lbf/s = 745.69987 W), kgf, US gallon 3.785411784 L, pound 0.45359237 kg, inch 0.0254 m, foot 0.3048 m, standard gravity 9.80665 m/s2.
- ISO 80000-1/-3 (percent, ppm, revolution = 2 pi rad), UCUM spellings as inspiration for vendor unit strings.
- MTConnect 2.7 XSD (local copy above) for DataItem types, subTypes, units and statistics.

## Latent-world model

`generator/generate.py` (seed `SEED = 20261215`; per-pair RNG `numpy.random.default_rng([SEED, pair_index])`;
29 rows per pair: rows 0-3 give `sample_values` (arrays: rows 0-2), rows 4-28 are the 25 held-out instances).
Re-running produces byte-identical outputs (checked by hashing two consecutive runs).

For each of 12 assets the generator declares:
- **latent signals** in SI: quantity kind, generator (normal / choice for set points / monotone counter),
  role (actual vs commanded), pressure stored as *absolute* Pa (latent barometric pressure is the
  standard atmosphere 101 325 Pa at every site, so gauge = absolute - 101 325 Pa), differential
  pressures stored as differences, optional per-row trace (time window, spatial scan or per-step array)
  of length n;
- **latent non-numeric variables**: event time, logging/ingest time (event + random lag), row index,
  globally unique serials, per-batch/per-day counters, lifetime counters, labels and codes;
- a **source rendering**: each column binds to one latent variable plus a vendor unit, vendor pressure
  reference (gauge/absolute/unstated), view (instantaneous = last sample, window mean/max, array),
  rounding, and a vendor spelling of the unit (e.g. `barg`, `mbar(a)`, `bar(ü)`, `psi rel.`, `MPa(g)`,
  `in. H₂O`, `mm WC`, `1/s`, `min⁻¹`, `r/min`, `℃`, `deg C`, `kW·h`, `Vol.-%`, `% r.h.`, `mm s⁻¹`,
  `US tons`, `% Mn`, `spm`, unit omitted). Some documentation deliberately withholds the truth
  (pressure reference not stated, unit not stated, column named `Temp_2` with description "Temperature 2");
- a **target selection** of MTConnect 2.7 DataItems, each bound to a latent signal/variable or to
  nothing (non-match).

Reference answers are derived only from these bindings: the source column is the one bound to the same
latent variable; `reduce` follows from target statistic vs. column view (array + MAXIMUM -> max, etc.);
`ops` are the composition of the two affine unit maps (`SI = a x + b`) plus the gauge/absolute shift,
i.e. `scale = a_s/a_t`, `offset = (b_s + shift_s - shift_t - b_t)/a_t`. Latent target values
(`generator/latent_truth.json`) are computed from the **un-rounded** latent signals, so the self-check
is a genuine test that the published ops reproduce the world (max relative error 5.2e-4, caused by
export rounding). `generator/latent_world.json` dumps the latent signal specs and column bindings.

Equipment families: rotary screw air compressor, rotary cement kiln, CNC machining centre spindle,
centrifugal water pump, single-screw pipe extruder, fire-tube steam boiler, hydraulic injection moulding
machine, induction melting furnace, hydraulic stamping press, vacuum heat-treatment furnace, baghouse
dust collector with ID fan, diesel generating set.

## Counts

- pairs: 12; source columns per pair 15-19; targets per pair 10-12
- decisions (targets): 130
- non-matches: 27 (20.8%): 6 `valid_non_match`, 21 `near_miss_non_match`
- mapped decisions: 103, of which 6 need an array reduction (max 3, mean 2, sum 1)

Tag counts (one decision can carry several tags):

| tag | count |
|---|---|
| scale_conversion | 48 |
| identity | 44 |
| sibling_same_dimension | 33 |
| unit_spelling | 30 |
| near_miss_non_match | 21 |
| pressure_reference | 21 |
| aggregation | 17 |
| quantity_kind_ambiguity | 16 |
| identifier | 9 |
| setpoint | 9 |
| offset_conversion | 8 |
| cardinality | 6 |
| temporal | 6 |
| valid_non_match | 6 |
| undocumented_semantics | 5 |

Tag meanings: as in the task vocabulary. `cardinality` = source is an array that must be reduced;
`aggregation` = target or source carries a window/statistic (incl. schema-level "15-minute averages");
`undocumented_semantics` = the export does not document something needed (pressure reference, unit,
or which sensor a column is), so the answer cannot be derived from the source schema alone.
No tags were added beyond the given vocabulary.

## Limitations

- Synthetic data, not industrial data: Gaussian noise, constant barometric pressure, idealised traces;
  real exports have drift, gaps, outliers, mixed encodings and inconsistent rows.
- Written by an agent from the same underlying LLM family as the author of the tool to be evaluated,
  so shared priors (favourite unit spellings, typical MTConnect choices, what counts as a near-miss)
  may correlate with the tool despite file-level isolation.
- Some reference decisions involve judgement that a domain expert could dispute, e.g. treating a
  differential pressure as a non-match for MTConnect `PRESSURE` (defined relative to atmosphere),
  mapping a cumulative kWh meter to `ELECTRICAL_ENERGY`, a "per-batch position" to `PART_INDEX`,
  an export-level 15-minute average to `statistic=AVERAGE`, or using `statistic` for spatial arrays
  (kiln shell scan, per-cylinder exhaust). The rationale field states the latent truth for each.
- `undocumented_semantics` cases are scored against the latent truth although the documentation does
  not reveal it; a tool that abstains there is behaving reasonably.
- Each mapped target has exactly one correct source column; multi-column derivations (e.g. torque from
  power and speed) are deliberately treated as non-matches.
- Only 5 `undocumented_semantics` and 6 `temporal` decisions: small cells, wide uncertainty.
- Strings and timestamps are compared exactly; time-zone conversions are present only as distractors
  (no target requires re-formatting a timestamp, since the allowed ops cannot express it).
