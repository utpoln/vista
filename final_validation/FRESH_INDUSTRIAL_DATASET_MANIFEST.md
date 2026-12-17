# Fresh industrial dataset (dataset `I`): manifest

**Frozen:** tag `fresh-data-freeze-r1`. It replaces `fresh-data-freeze`, which had a builder matching defect for one I_03 description (DECISION_LOG D14.7). Checksums are in `final_validation/FRESH_DATA_CHECKSUMS.sha256`.

**Built by:** `scripts/data_prep/build_fresh_industrial.py`. It was written after tag `v2-freeze`, and `src/` has not changed since that tag.

**Reference:** none exists yet. It will come only from two independent human annotators and an adjudicator; see `RESEARCHER_ACTIONS_REQUIRED.md`.

**Methods run on I so far:** none (no VISTA, no baseline, no LLM).

## Families

| Pair | Family | Source (licence) | Documentation used verbatim | Source columns | Targets (decisions) |
|---|---|---|---|---|---|
| I_01 | Water-pump testbed | SKAB, github.com/waico/SKAB, `data/valve1/0.csv` (repository licence GPL-3.0) | README column list | 9 | 13 |
| I_02 | Boiler feed (centrifugal) pump A | CIRA Centrifugal Pump Dataset, doi:10.5281/zenodo.15301820, `A_2024-04-10.csv` (CC-BY-4.0) | README column table (prefix X = pump label) | 11 | 14 |
| I_03 | Wind turbine (Senvion MM92, Kelmarsh 1), 10-min SCADA 2021 | Kelmarsh wind farm data, doi:10.5281/zenodo.5841834 (CC-BY-4.0) | file header, `Kelmarsh_WT_dataSignalMapping.csv`, record description | 27 of 464 (fixed list) | 24 |
| I_04 | Wind farm grid (fiscal) meter | same record, `Kelmarsh_Grid_3088.zip` | file header only (units in the column names) | 6 | 9 |
| I_05 | Fan coil unit (**simulated values**, HVACSIM+) | LBNL FDD Data Sets, doi:10.25984/1881324 (OpenEI submission 5763), `FCU_FaultFree.csv` | inventory report, Table 1 | 30 | 17 |
| I_06 | Wind farm production meter (PMU) | Kelmarsh, `Kelmarsh_PMU_3089.zip` | file header only | 21 of 75 (fixed list) | 20 |
| **Total** | 6 families, 3 providers | | | 104 | **97** |

Each pair includes 3 sample values per source column and 25 held-out instance rows.

**Instance-row rule** (identical for all families, applied before any method was run):
- use only rows that are complete on the selected columns;
- prefer rows in which at most 10% of the numeric values are 0 (equipment idle);
- if such rows are too few, fall back to all complete rows. This happened in I_05, where 26% of instance values are 0.

**Targets:** MTConnect 2.7 SAMPLE DataItems with type, units, subType (ACTUAL / TARGET / COMMANDED) and statistic, all taken from `MTConnectDevices_2.7.xsd`. They were chosen by the dataset builder, an AI assistant, from the documentation. The builder added distractors without recording which targets they are:
- sibling quantities and components;
- other statistics (MAXIMUM / STANDARD_DEVIATION vs the plain value);
- PRESSURE vs PRESSURE_ABSOLUTE;
- ACTUAL vs TARGET/COMMANDED;
- interval vs accumulated energy;
- AC vs DC;
- quantities with no plausible source.

No correspondence or answer was written anywhere.

## Documentation defects kept as found (not corrected)
- **SKAB:**
  - The README documents `RateRMS`, but the file column is `Volume Flow RateRMS`, which therefore has no per-column description.
  - The README carries a notice that the testbed is under repair.
- **CIRA:**
  - The file README documents `X_Temp.SV` and `X_Pres.SV`, but the file has `A_Temp.PV` and `A_Pres.PV`; these two columns therefore have no per-column description.
  - The README describes `X_ACR_*.PV` as "Displacement … m/s", whereas the newer Zenodo record description (revision 8) calls the same columns "vibrational velocity … m/s". Annotators can see both, through the URL in the package; methods see only the README excerpt.
- **Kelmarsh turbine:**
  - The signal mapping gives the unit of `Power` as **kWh**, while the export header says `Power (kW)`. It gives gear-oil pressure in bar with no gauge/absolute reference.
  - The turbine power factor is `cosphi`, while the grid and PMU meters report `tanphi`.
- **Kelmarsh grid and PMU meters:** there is no per-column documentation. Units appear only in the column headers. This is a borderline case for inclusion criterion 2 (DECISION_LOG D14.2), and a sensitivity analysis excluding I_04 and I_06 is pre-declared.
- **LBNL FCU:**
  - Units are imperial: °F, GPM, CFM, rev/s.
  - Valve positions are given as "Open(0-1)".
  - Set points and actual values are separate points.
  - Four multi-line descriptions from the PDF table were transcribed by hand (in the builder code, marked as verbatim).

## Construction choices (DECISION_LOG D14.1; made before any reference or prediction existed)
- **Kelmarsh export year:** 2021, because the 2016 export lacks 4 of the selected signals.
- **Empty columns:** columns with no value in the export are dropped. This removed, for example, the grid meter's energy counter and tanphi columns.
- **PMU family:** added to reach six families.

## Candidates considered and excluded
| Candidate | Reason for exclusion |
|---|---|
| NASA milling data set | Download returned HTTP 403 |
| Tennessee Eastman process | No accessible per-variable unit documentation |
| Further Kelmarsh/Penmanshiel exports | Same provider and schema; would add correlated pairs, not independent families |

## Limitations
- **Size:** 97 decisions over 6 families, slightly below the 100–150 target. Three of the pairs (I_03, I_04, I_06) come from one provider, Cubico/Greenbyte, so the families are not fully independent.
- **Statistical power:** with 6 pairs, the exact sign-flip test has a minimum two-sided p of 0.031. Under the frozen Holm adjustment over four tests, the I hypotheses therefore **cannot reach Holm-adjusted p < 0.05**. A protocol amendment is needed before annotation and inference, or I must be reported descriptively. See `RESEARCHER_ACTIONS_REQUIRED.md`, item A1.
- **Selection:** the targets were selected by an AI assistant. Even without recording answers, the selection embeds its view of what is matchable.
- **Simulated data:** I_05 values are simulated and are not described as plant data anywhere.
- **Licensing:**
  - SKAB is distributed in a GPL-3.0 repository. Redistributing its schema and 28 sample rows within an MIT-licensed artefact needs the researcher's check.
  - The CC-BY-4.0 sources require attribution, which is given in `provenance`.
- **Raw files:** these are git-ignored (`data/fresh/industrial/raw/`) and are not redistributed. `build_fresh_industrial.py` rebuilds the processed files from the public downloads listed above.
