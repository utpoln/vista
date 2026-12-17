# Reproducibility

Three levels of reproduction are possible. Only the first two use public material.

| Level | What it reproduces | Needs | Exact? |
|---|---|---|---|
| 1. Confirmatory tests from aggregates | p-values and Holm adjustments of H1-I, H2-I, H1-S, H2-S | this repository | **yes** |
| 2. Full pipeline with new model responses | datasets, LLM proposals, VISTA decisions, all metrics and tests | this repository, the public source data, and a local Ollama server (default) or another OpenAI-compatible endpoint | **no**: new responses need not match the originals |
| 3. Exact offline reproduction | every reported number, from the original cached responses | the non-public reproducibility artifact (MindRouter response cache) | yes, but **not publicly available** |

Setup for all levels:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q          # offline: unit, regression and mocked-backend tests (one test is skipped without the non-public decision files)
```

Offline check of the validation layer without any LLM: `python examples/offline_validation.py` (README Section 1.7).

## Level 1: confirmatory tests from cluster-level counts (public, exact)

`results/final/per_cluster.csv` contains, for every independent cluster and method, the counts of wrong, written, correct and required values, with models pooled. The frozen test needs only these counts: the exact two-sided sign-flip test on Σ d_k, followed by Holm over four tests.

```bash
.venv/bin/python analysis/tests_from_cluster_counts.py
```

Expected output, identical to `results/v2/confirmatory_IS/primary_hypotheses.csv`:

```
test  comparison          clusters nonzero silent_a silent_b  delta        p   p_holm supported
H1-I  vista_v2 vs direct        10      10    0.017    0.238 -0.220 0.001953 0.005859  True
H2-I  vista_v2 vs b8            10       5    0.017    0.072 -0.055 0.062500 0.062500 False
H1-S  vista_v2 vs direct        12      12    0.018    0.272 -0.254 0.000488 0.001953  True
H2-S  vista_v2 vs b8            12       8    0.018    0.069 -0.051 0.007812 0.015625  True
```

The bootstrap confidence intervals, costs and break-even ratios need decision-level data. They are published as results in `results/v2/confirmatory_IS/`, but they cannot be recomputed from public material.

## Level 2: re-running the pipeline with new model responses (public, not exact)

### 2a. Data
- **Synthetic Dataset S:** `data/fresh/synthetic/` (generator in `data/fresh/synthetic/generator/`).
- **Dataset I:** 9 of 12 pairs are included in processed form. To rebuild all 12 from the public sources:
  ```bash
  .venv/bin/pip install pyarrow            # 3W Parquet; pdftotext (poppler) is also required
  .venv/bin/python scripts/data_prep/fetch_fresh_industrial_raw.py     # checks data/fresh/industrial/RAW_CHECKSUMS.sha256
  .venv/bin/python scripts/data_prep/build_fresh_industrial.py
  shasum -a 256 -c final_validation/FRESH_DATA_CHECKSUMS.sha256         # processed files as used in the paper
  ```
  Providers may revise their files; mismatches are reported, not hidden.

  **Note on references.** The public reference covers the 9 included pairs (see `data/fresh/industrial/REFERENCE_README.md`). The docstring of `build_fresh_industrial.py` describes the originally planned human annotation. That plan was replaced before inference by Amendment 2 (`final_validation/AMENDMENT_2_ADOPTION.md`): the references are documentation-derived.
- **Development datasets A, B and C:** `data/processed/`, `data/synthetic/` and `data/ground_truth/`. Raw sources are re-fetched with `scripts/data_prep/download_data.sh`.

### Offline check without any LLM
The pipeline runs offline with the non-LLM proposers (exact and lexical matching), with and without VISTA. This exercises datasets, references, VISTA v2 and the metrics:

```bash
mkdir -p out
VISTA_VERSION=2 .venv/bin/python scripts/evaluate.py --pairs "I:fresh,S:fresh" --v2 --no-embedding --models none --out out/nonllm_v2.csv
```

The industrial part covers the 9 public pairs. For the confirmatory analysis of non-LLM proposers on Dataset S, see `results/v2/S_offline/`.

### 2b. New inference (default: local Ollama)
VISTA does not depend on an inference provider. The manuscript's responses came from MindRouter. The public default is a local [Ollama](https://ollama.com) server through its OpenAI-compatible endpoint, `http://localhost:11434/v1`, with no account or key. Installation and setup are in README Section 1.

```bash
ollama pull llama3.1:8b
ollama serve                                         # unless the Ollama app or service is already running
python -m vista_backends check                       # lists available models; makes no generation request
python -m vista_backends infer --pairs S:fresh --run local_S
python -m vista_backends infer --pairs I:fresh --run local_I
```

How the adapter works:
- The adapter (`vista_backends/`) is separate from the frozen code.
- It sends the study's prompts and generation parameters (`prompts/`, `configs/models.yaml`) unchanged.
- It caches each response under the study's cache key in `experiments/raw_outputs/ollama_cache/`. The key uses the study model identifier, for example `openai/gpt-oss-120b`, even when Ollama's name differs (`gpt-oss:120b`).
- The backend and the model name it was sent under are recorded in every cache entry.

Optional larger models: `mistral-small:22b` and `openai/gpt-oss-120b` (README Section 1.11).

**MindRouter (optional, institutional access):**

```bash
export MINDROUTER_API_KEY=...                        # your own credential; read at run time, never written to disk
python -m vista_backends infer --backend mindrouter --pairs S:fresh --models "openai/gpt-oss-120b,mistral-small:22b,llama3.1:8b" --run mr_S
```

The study's original scripts, `scripts/run_inference.py` and `scripts/evaluate.py`, are unchanged. They use MindRouter and the cache folder `experiments/raw_outputs/llm_cache/` directly.

**Why local results differ.** Local runs use quantized model builds, a different inference engine and hardware, and possibly a shorter context. Their LLM proposals, and therefore the metrics, will generally differ from the paper's (README Section 1.12). VISTA's decisions are deterministic given the proposals.

**Live compatibility.** The adapter is tested offline against a mock of Ollama's OpenAI-compatible API (`tests/test_backends.py`). It has **not** been run against a live Ollama server.

### 2c. Evaluation and analysis (offline, from your cache)
```bash
mkdir -p out
python -m vista_backends evaluate --pairs "I:fresh,S:fresh" --posthoc --out out/v1.csv
python -m vista_backends evaluate --pairs "I:fresh,S:fresh" --v2 --out out/v2.csv
python analysis/confirmatory_v2.py --v1 out/v1.csv --v2 out/v2.csv --scopes "I,S" --proposer llm \
    --label exploratory --clusters data/fresh/industrial/clusters.json --out out/analysis
```

What `evaluate` does:
- It runs `scripts/evaluate.py` on the selected backend's cache: Ollama by default, or `--backend mindrouter`.
- It sets `VISTA_VERSION=2` for `--v2`.
- It defaults to the backend's default model; pass `--models` for others.
- On Ollama it skips the embedding baseline, which needs MindRouter's embedding model.

Use `--label exploratory`: a re-run on new responses is not the confirmatory test. `scripts/run_final_validation.sh` documents the exact stage sequence used in the study. Its safety checks refer to the research repository (tag `v2-freeze`, audit copies of the reference), so in this public repository use the commands above.

## Level 3: exact offline reproduction (not public)

The reported numbers were reproduced byte-identically, without network access, from a local reproducibility artifact. The artifact contains the cached MindRouter responses (`experiments/raw_outputs/`) and the decision-level outputs. **It is not publicly redistributed** while permission to redistribute MindRouter outputs is being clarified.

## Integrity of the frozen material
`src/`, `prompts/` and `configs/` are the frozen VISTA v2 implementation (the inference backends in `vista_backends/` and the examples are not part of it) (tag `v2-freeze` of the research repository, commit 89ab0d5). Verify them with:

```bash
shasum -a 256 -c final_validation/FROZEN_V2_CHECKSUMS.sha256       # all OK except analysis/confirmatory_v2.py (expected, see below)
shasum -a 256 -c final_validation/AMENDMENT_1_CHECKSUMS.sha256     # all OK except AMENDED_CONFIRMATORY_PROTOCOL.md (expected)
shasum -a 256 -c --ignore-missing final_validation/FINAL_RESULTS_CHECKSUMS.sha256
```

Two mismatches are expected and documented at the end of `final_validation/AMENDED_CONFIRMATORY_PROTOCOL.md`:
- **`analysis/confirmatory_v2.py`** gained the `--clusters` option under Amendment 1, which was adopted before the Dataset I expansion and before any inference. Without `--clusters` its output is identical. The amended file matches `AMENDMENT_1_CHECKSUMS.sha256`.
- **The amended protocol** received an appended checksum note after its tag. No content above that note changed.

`FINAL_RESULTS_CHECKSUMS.sha256` also lists files that are not public (logs, decision-level outputs, the reference audit copies); `--ignore-missing` skips them. The protocol and amendments are in `final_validation/` (FROZEN_V2_PROTOCOL.md, AMENDED_CONFIRMATORY_PROTOCOL.md, AMENDMENT_2_*.md).

## MindRouter

The original inference used MindRouter (<https://mindrouter.ai>):

> Sheneman, L. (2026). MindRouter: Open-source LLM inference gateway for institutional AI sovereignty. In *Proceedings of PEARC '26*, pp. 54:1–54:4. ACM. https://doi.org/10.1145/3785462.3815861
