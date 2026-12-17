# Third-party notices

This repository contains files derived from third-party datasets and specifications. **They remain under their original licences.** Any licence later applied to the original VISTA code does **not** apply to them.

Each derived file contains, at most:
- schema information (column names, datatypes, units);
- per-column documentation copied verbatim from the provider;
- three visible sample values per column;
- up to 25 held-out instance rows.

Every processed file records its source in its `provenance` field.

## Confirmatory Dataset I (`data/fresh/industrial/processed/`)

| Pair(s) | Source | Licence | Included here |
|---|---|---|---|
| I_02 | CIRA Centrifugal Pump Dataset, Zenodo, doi:10.5281/zenodo.15301820 | CC BY 4.0 | processed pair |
| I_03, I_04, I_06 | Kelmarsh wind farm data (Cubico Sustainable Investments), Zenodo, doi:10.5281/zenodo.5841834 | CC BY 4.0 | processed pairs |
| I_05 | LBNL Fault Detection and Diagnostics Data Sets, doi:10.25984/1881324 (simulated values) | CC BY 4.0 | processed pair |
| I_07 | Petrobras 3W Dataset 2.0.0, github.com/petrobras/3W | CC BY 4.0 (data files) | processed pair |
| I_08 | Cranfield University PRONTO heterogeneous benchmark, Zenodo, doi:10.5281/zenodo.1341583 | CC BY 4.0 | processed pair |
| I_10 | PreDist (enercity / Fraunhofer IEE), Zenodo, doi:10.5281/zenodo.17522255 | CC BY 4.0 | processed pair |
| I_11 | CFAA (UPV/EHU) machine-tool axes heating data, Zenodo, doi:10.5281/zenodo.16579804 | CC BY 4.0 | processed pair |
| I_01 | SKAB, Skoltech, github.com/waico/SKAB | GPL-3.0 repository licence; no separate data licence | **not included** (acquisition and rebuild scripts only) |
| I_09 | HAI 21.03, National Security Research Institute, github.com/icsdataset/hai | stated inconsistently (CC BY-SA 4.0 / CC BY 4.0) | **not included** |
| I_12 | Soliterm Group solar process-heat plant, Zenodo, doi:10.5281/zenodo.18798441 | CC BY-SA 4.0 | **not included** |

Full source descriptions and file names: `final_validation/EXPANDED_DATASET_I_MANIFEST.md` and `final_validation/FRESH_INDUSTRIAL_DATASET_MANIFEST.md`. Raw-file checksums: `data/fresh/industrial/RAW_CHECKSUMS.sha256`.

## Development Dataset B (`data/processed/dataset_b/`)

| File | Source | Licence |
|---|---|---|
| B_ai4i | AI4I 2020 Predictive Maintenance Dataset, UCI ML Repository id 601 (Matzka 2020) | CC BY 4.0 |
| B_hydraulic | Condition monitoring of hydraulic systems, UCI id 447 (Helwig et al. 2015) | CC BY 4.0 |
| B_ccpp | Combined Cycle Power Plant, UCI id 294 (Tüfekci 2014) | CC BY 4.0 |
| B_gasturbine | Gas Turbine CO and NOx Emission, UCI id 551 (Kaya et al. 2019) | CC BY 4.0 |
| B_naval | Condition-based maintenance of naval propulsion plants, UCI id 316 (Coraddu et al. 2016) | CC BY 4.0 |
| B_metropt3 | MetroPT-3, UCI id 791 (Davari et al. 2021) | CC BY 4.0 |
| B_steel | Steel Industry Energy Consumption, UCI id 851 (Sathishkumar et al. 2021) | CC BY 4.0 |
| B_cmapss | NASA C-MAPSS turbofan degradation data (Saxena & Goebel 2008), NASA open data | U.S. Government work / NASA open data. The sensor names, descriptions and units are factual entries taken from Table 2 of Saxena et al. (2008), *Damage propagation modeling for aircraft engine run-to-failure simulation*, PHM 2008, with citation. |

`data/raw/uci_meta/*.json` holds UCI dataset metadata (CC BY 4.0), as returned by the UCI API.

## Development Dataset A (`data/processed/dataset_a*`)

Valentine benchmark datasets (Koutras et al. 2021), Zenodo record 5084605, **CC BY 4.0**. The files contain column names, inferred datatypes, three sample values per column and the Valentine reference mappings.

## MTConnect

- `data/raw/mtconnect/MTConnectDevices_2.7.xsd` and `MTConnectStreams_2.7.xsd`: MTConnect Institute, github.com/mtconnect/schema, **Apache License 2.0** (full text: `data/raw/mtconnect/LICENSE_mtconnect_schema.txt`).
- `data/processed/mtconnect_sample_types.csv`: factual type/unit pairs extracted from the MTConnect SysML model. The model itself is **not** redistributed, because no licence file was found.

## Software dependencies

Installed from PyPI under their own licences and not vendored here: NumPy, pandas, SciPy, Pint, RapidFuzz, PyYAML, Requests, Matplotlib, statsmodels; optionally Valentine and pytest.

## MindRouter

LLM inference used MindRouter (<https://mindrouter.ai>), open-source software released under the Apache 2.0 licence according to its website. No MindRouter code is included in this repository. Model outputs obtained through MindRouter are **not** included (see `DATA_AVAILABILITY.md`).
