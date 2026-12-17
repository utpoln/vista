# Changelog

## Unreleased (2026-12-17): documentation only

No code, data, reference or result changed; `src/`, `prompts/` and `configs/` remain identical to tag `v2-freeze`.

- **Architecture figure:** `docs/figures/vista_architecture.{svg,png,pdf}` with its TikZ source and build script. It replaces the ASCII sketch in README Section 5 and shows the applicability gate, the three-valued constraints with NA as a separate status, evidence obligations, the bounded repair (one repair, re-evaluated once) and the outcomes, of which only ACCEPT and ACCEPT_REPAIRED write values.
- **Terminology (2026-12-17):** the manuscript now calls the final implementation simply VISTA (v1 = initial implementation of the development study). Figure 1 title and confirmatory figure legends updated accordingly; no code or result changed.
- **Architecture figure, revised (2026-12-17):** larger text (7–8 pt), an explicit input→proposer arrow, gate outcomes, NO_MATCH decided before the gate as in `engine.py`, and the triggers of both repairs.
- **LIMITATIONS:** corrected the cluster statement. The three Kelmarsh pairs share provider, site and export system and form one of the ten industrial clusters.

## v1.1.0 (2026-12-16): local inference with Ollama by default

VISTA v2 itself is unchanged: `src/`, `prompts/` and `configs/` are identical to v1.0.0 and to tag `v2-freeze`. No data, reference or result changed.

- **New `vista_backends/` package,** separate from the frozen code. It is an OpenAI-compatible inference adapter, with commands `python -m vista_backends check | infer | evaluate`:
  - The default backend is a local [Ollama](https://ollama.com) server (`http://localhost:11434/v1`, no key), with Llama 3.1 8B as the default model.
  - MindRouter remains an optional backend.
  - The study's prompts, parameters and cache-key format are used unchanged.
- **New examples:**
  - `examples/offline_validation.py`: VISTA with a lexical matcher and no LLM;
  - `examples/ollama_example.py`: a local LLM followed by VISTA v2, scored against the reference.
- **New tests:** `tests/test_backends.py` checks the adapter against a mock of Ollama's API. It has not been run against a live Ollama server.
- **Documentation:**
  - The README starts with Ollama installation and local execution; MindRouter moved to "Alternative inference backends".
  - The notes on why local results differ from the paper were updated in REPRODUCIBILITY and LIMITATIONS.
- `pyproject.toml` installs `vista_backends` alongside `vista`.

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
