# SELF_CHECK — fresh synthetic benchmark (dataset S)

Produced by `generator/self_check.py` (own code only: JSON, numpy-free replay of ops; no project package, validator, matcher or LLM was used).

Result: **PASS** (0 failures)

## Checks performed

1. All 24 processed JSON files, reference.json and latent_truth.json parse as JSON.
2. Header fields, synthetic disclaimer in each source description, 15-25 source columns, 8-12 targets, 3-5 sample values, array samples are lists.
3. 25 instance rows per pair, keys equal source attribute names, no instance row equal to a sample row, array lengths match `structure`.
4. Every target has exactly one reference entry; every reference source exists in the source schema; tags from the documented vocabulary; non-matches have ops=null and reduce=null.
5. For every mapped target, reduce+ops applied to each of the 25 instance rows reproduce the latent target value (generator/latent_truth.json, computed from un-rounded latent signals) within relative tolerance 2e-3; strings/integers/timestamps must match exactly.
6. MTConnect: type in DataItemEnumEnum of MTConnectDevices_2.7.xsd; subType in DataItemSubEnumEnum; statistic in DataItemStatisticsEnum; unit in UnitsEnum; SAMPLE types present in mtconnect_sample_types.csv with the same unit; EVENT types not in the SAMPLE table.

## Summary

- pairs: 12
- decisions (targets): 130
- non-matches: 27 (20.8%)
- numeric/string value comparisons: 2575
- max relative error of ops replay vs latent: 5.23e-04 (tolerance 0.002)

| pair | family | source cols | targets | non-matches |
|---|---|---|---|---|
| S_01 | rotary screw air compressor | 18 | 12 | 2 |
| S_02 | rotary cement kiln | 16 | 10 | 2 |
| S_03 | CNC machining centre spindle | 17 | 11 | 2 |
| S_04 | centrifugal water pump | 15 | 10 | 2 |
| S_05 | single-screw plastic pipe extruder | 19 | 11 | 2 |
| S_06 | fire-tube steam boiler | 17 | 11 | 2 |
| S_07 | hydraulic injection moulding machine | 18 | 11 | 3 |
| S_08 | induction melting furnace | 17 | 11 | 2 |
| S_09 | hydraulic stamping press | 16 | 10 | 2 |
| S_10 | vacuum heat-treatment furnace | 15 | 10 | 2 |
| S_11 | baghouse dust collector with ID fan | 16 | 11 | 3 |
| S_12 | diesel generating set | 17 | 12 | 3 |

## Tag counts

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

## Failures

none
