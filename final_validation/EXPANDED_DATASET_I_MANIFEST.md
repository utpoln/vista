# Expanded dataset I: manifest (amendment 1, 2026-12-15)

**Basis:** decision A1, approved by the researcher; `AMENDED_CONFIRMATORY_PROTOCOL.md` (tag `amendment-1`).

**Size:** 12 pairs in **10 independent clusters**, **179 target decisions** per proposer and model (target 150–180). The original 6 pairs (97 decisions, tag `fresh-data-freeze-r1`) are unchanged byte for byte. The six new families were added after the amendment was committed. They were built with the unchanged builder rules, and no reference, annotation or prediction exists for any pair.

**Builder:** `scripts/data_prep/build_fresh_industrial.py`.

**Raw downloads:** `scripts/data_prep/fetch_fresh_industrial_raw.py`, with checksums in `data/fresh/industrial/RAW_CHECKSUMS.sha256`.

**Processed checksums:** `final_validation/FRESH_DATA_CHECKSUMS.sha256`.

**Frozen components:** the VISTA v2 implementation, parser, extractor, prompts and policies were not changed, and none was run on these data.

## Families
| Pair | Cluster | Provider / source | Domain | Source cols (with doc. unit) | Targets | Licence (data) |
|---|---|---|---|---|---|---|
| I_01 | I_01 | Skoltech, SKAB (GitHub waico/SKAB) | water-pump testbed | 9 (7) | 13 | GPL-3.0 repository licence, no separate data licence |
| I_02 | I_02 | CIRA, centrifugal pump (Zenodo 15301820) | heating plant boiler-feed pump | 11 (8) | 14 | CC BY 4.0 |
| I_03 | KELMARSH | Cubico/Greenbyte, Kelmarsh (Zenodo 5841834) | wind turbine SCADA | 27 (24) | 24 | CC BY 4.0 |
| I_04 | KELMARSH | same | wind-farm grid meter | 6 (0) | 9 | CC BY 4.0 |
| I_05 | I_05 | LBNL FDD data sets (doi:10.25984/1881324), **simulated values** | fan coil unit | 30 (29) | 17 | CC BY 4.0 |
| I_06 | KELMARSH | same as I_03 | production meter | 21 (0) | 20 | CC BY 4.0 |
| **I_07** | I_07 | Petrobras, 3W Dataset 2.0.0 (GitHub petrobras/3W) | offshore oil well (real well WELL-00001, normal operation) | 19 (18) | 14 | CC BY 4.0 (data files) |
| **I_08** | I_08 | Cranfield University, PRONTO benchmark (Zenodo 1341583) | three-phase flow facility, DeltaV | 32 (0; file label row + report Table 2) | 14 | CC BY 4.0 |
| **I_09** | I_09 | National Security Research Institute (Korea), HAI 21.03 (GitHub icsdataset/hai) | HIL testbed, boiler process P1 | 39 (38) | 15 | **inconsistent**: README CC BY-SA 4.0, metadata table CC BY 4.0. Treated as CC BY-SA 4.0 |
| **I_10** | I_10 | enercity / Fraunhofer IEE, PreDist (Zenodo 17522255) | district-heating substation | 15 (14) | 13 | CC BY 4.0 |
| **I_11** | I_11 | CFAA, UPV/EHU, machine tool axes heating data (Zenodo 16579804) | large machining centre, SINUMERIK 840D sl | 41 (39) | 17 | CC BY 4.0 |
| **I_12** | I_12 | Soliterm Group, Izmir solar process-heat plant (Zenodo 18798441) | parabolic-trough solar field and absorption chiller | 7 (6) | 9 | CC BY-SA 4.0 |

**Independence:**
- No provider occurs twice outside the KELMARSH cluster.
- No provider occurs in datasets A, B or C. B uses AI4I, ZeMA hydraulic, CCPP, gas turbine, naval, MetroPT-3, steel and C-MAPSS. ZeMA was therefore not considered for I.

## Selection rules for the new families (fixed before building, the same kind as for I_01–I_06)
- **File:** one deterministic file per family.
  - 3W: the lexicographically first file of the lowest real well in class 0 (normal operation).
  - PRONTO: the process-data file of the first test (Test10).
  - HAI: the first training file of the latest version with a public CSV in the repository (21.03).
  - PreDist: substation 1 of manufacturer 1 (the lowest ID).
  - CFAA: the internal CNC variable file. The external thermocouple/IDS file was not used.
  - Soliterm: the only data file.
- **Columns:** all data columns. The following are excluded:
  - labels (3W `class`/`state`, HAI `attack*`);
  - other HAI processes (only boiler process P1 is used);
  - columns empty in the file (the empty-column rule of I_04 and I_06, which removed 9 of the 27 3W variables).
- **Documentation:** copied verbatim and matched by exact column name. Particular cases:
  - **3W:** `dataset.ini` gives the units.
  - **PRONTO:** the column names are DeltaV tags such as `FT305/OUT.CV`. The report's Table 2 lists tags in a different form (e.g. `FT305/302`, and several variables under one tag), so it is given at schema level only. The file's own label row is the per-column description.
  - **HAI:** the "HAI data points" table (range, unit, description) is used.
  - **PreDist:** `feature_descriptions.csv` is used.
  - **CFAA:** the record description documents units per variable pattern (`[Axis]PositionActual (mm or degree depending on axis)`), applied to the matching columns.
  - **Soliterm:** `data_channels` in `Izmir__parameters.json` (Pint unit strings) is used.
- **Rows:** `rows_for` (unchanged), giving 3 sample rows and 25 held-out instance rows.
- **Targets:** MTConnect 2.7 SAMPLE DataItems chosen by the dataset builder (the AI assistant), 9–17 per family, including targets without any source. No correspondence was recorded.

## Measurement-semantic content (verbatim documentation, nothing added)
**I_07 (3W):**
- pressures are in Pa with no gauge/absolute statement;
- gas-lift flow is in m³/s;
- downhole gauge values are 0 in the sample rows (sensor state as recorded).

**I_08 (PRONTO):**
- pressures are in barg (gauge);
- air flows are in Sm³/h (standard conditions);
- water flows are in kg/s (mass);
- water-tank level is in m and other levels in %;
- column labels are partly empty or repeated (e.g. two columns labelled `Air In 1` and one labelled `Air In1`).

**I_09 (HAI):**
- flow transmitters are documented in mmH₂O (differential pressure), next to converted l/h columns;
- set points, commands and positions are separate points;
- temperatures use the "℃" symbol;
- pump points documented as Boolean contain the value 540833 in the file.

**I_10 (PreDist):**
- the heat meter reports energy in kWh, volume in m³, power in kW and flow in l/h;
- "heat circuit 2" is the domestic hot water circuit.

**I_11 (CFAA):**
- units are documented as "mm or degree depending on axis" and "rpm or mm/min depending on axis";
- load is in % of rated value, and power and current are per drive.

**I_12 (Soliterm):**
- thermal power is in kW (solar field output and cooling power);
- flow is in m³/h;
- DNI is in W m⁻², which has no MTConnect target type.

## Candidates considered and excluded (this round)
| Candidate | Reason |
|---|---|
| UCI Water Treatment Plant (UCI 106) | No units documented |
| UCI UR3 CobotOps (UCI 963) | No units documented |
| NIST campus PV arrays (doi:10.18434/M3S67G) | Data dictionary with units exists, but bulk files are served only through an interactive portal with a session token (Box API). Could be added only by a manual download by the researcher, and then only before annotation |
| Honda Research Institute smart-building data (Dryad doi:10.5061/dryad.73n5tb363, CC0) | Dryad returned HTTP 403/401 to scripted downloads |
| XAI4HEAT SCADA (Mendeley Data) | No per-variable unit documentation found; licence not stated in the API; same domain as PreDist |
| ZeMA electromechanical cylinder | Provider already in dataset B (hydraulic test rig) |
| Hybrid absorption chiller (Zenodo 17038927) | Design spreadsheets, no time-series data |
| Further PreDist substations, Kelmarsh/Penmanshiel exports | Same provider; would add correlated pairs, not independent clusters |

## Redistribution
- **CC BY 4.0** (CIRA, Kelmarsh, LBNL, 3W, PRONTO, PreDist, CFAA): the processed pairs may be redistributed with attribution, which is given in each pair's `provenance`.
- **Share-alike** (HAI as treated, Soliterm, CC BY-SA 4.0): derived files may be redistributed only under CC BY-SA 4.0, not under the project's MIT licence.
- **SKAB:** GPL-3.0 repository licence with no separate data licence. Whether GPL applies to the data is **uncertain**.
- **Release recommendation:**
  - do not include the processed I_01, I_09 and I_12 files in an MIT-licensed release;
  - ship `fetch_fresh_industrial_raw.py` together with `build_fresh_industrial.py`, which rebuild them from the public sources;
  - or license a data bundle containing them under CC BY-SA 4.0, after the researcher has checked SKAB.
- Raw files are git-ignored and never redistributed.

## Limitations
- Target selection was done by an AI assistant. It embeds that assistant's view of what is matchable, even though no correspondence was recorded.
- I_05 values are simulated. The HAI values come from a hardware-in-the-loop testbed (real controllers, simulated plant dynamics). They are not described as plant data anywhere.
- One file per family: within-family variation such as other wells, substations or tests is not sampled.
- The KELMARSH cluster contributes 53 of the 179 decisions. The primary statistic is decision-weighted, and the equal-weight sensitivity analysis addresses this.
