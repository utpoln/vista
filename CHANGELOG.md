# Changelog

## v1.0.0 (2026-12-16): first public release

First public release of the research repository. The version number refers to this **release**. The VISTA implementation it contains is **VISTA v2**: the frozen research implementation, identical to tag `v2-freeze` (commit 89ab0d5) of the private research repository.

Contents:
- **VISTA v2:** pressure-reference-aware unit parsing, angle-ambiguity abstention, order-independent two-pass alternative repair, and the applicability gate. Select it with `VistaConfig.v2()` and `VISTA_VERSION=2`; the default `VistaConfig()` without the variable is VISTA v1.
- **Baselines:** exact, lexical, embedding and Cupid matchers; the two-valued validators B8/B9.
- **Evaluation, statistics and figure/table scripts.** Includes `analysis/tests_from_cluster_counts.py` (new; reuses the frozen test functions).
- **Datasets, references, protocols, amendments and aggregate results,** as described in `DATA_AVAILABILITY.md`.

History of the research implementation (details in `final_validation/VISTA_V2_CHANGELOG.md`):

| Version | Description |
|---|---|
| v1 | Frozen protocol of the development study (tag `protocol-freeze` in the research repository) |
| v2 | Post-hoc corrections and extensions after the development study, frozen before the confirmatory data were built (tag `v2-freeze`) |
