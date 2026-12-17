# VISTA: Validation of Industrial Schemas for Trustworthy AI

**Evidence-aware semantic validation of LLM-generated schema mappings for risk-sensitive industrial data integration.**

VISTA is a deterministic validation layer. It sits between any schema-mapping proposer (an LLM, an embedding matcher or a lexical matcher) and an industrial data pipeline. It checks each proposed mapping against typed measurement-semantic constraints with three-valued outcomes. It requires target-specific evidence before it writes a value, and it applies only bounded, auditable repairs. Otherwise it rejects or abstains, with a reason.

This repository holds the research implementation (**VISTA v2**, frozen at the git tag `v2-freeze` of the research repository) and the material accompanying the manuscript:

> K. Naha. *VISTA: Constraint-Guided Semantic Validation of LLM-Generated Schema Mappings for Trustworthy Industrial Data Integration.* Manuscript prepared for submission to the *Journal of Intelligent Information Systems* (not yet published).

In the manuscript, "VISTA" denotes this final implementation. The development study used an initial implementation, VISTA v1; the version identifiers are kept here and in the result files for reproducibility.

> **Status:** research prototype. VISTA has not been deployed in an industrial system. Licensing of the original code is pending; see [Licensing](#21-licensing).

**No account or API key is needed.** VISTA's validation layer runs offline without any LLM. To generate new mapping proposals, the default is a free local model served by [Ollama](https://ollama.com). The manuscript's experiments used MindRouter, the University of Idaho's institutional inference gateway. VISTA itself does not depend on any inference provider: MindRouter is an optional backend (Section 2).

---

## 1. Quick start: run VISTA locally with Ollama

The steps below install Ollama, download Llama 3.1 8B (the default local model), install VISTA and run it. Every VISTA command shown here is part of this repository and was tested; see [What has and has not been tested](#110-what-has-and-has-not-been-tested).

### 1.1 Install Ollama

| System | How |
|---|---|
| **macOS** | Download the app from <https://ollama.com/download/mac>, open it and follow the prompts. Alternatively, with Homebrew: `brew install ollama` |
| **Linux** | `curl -fsSL https://ollama.com/install.sh \| sh` (installs a system service). Manual instructions: <https://github.com/ollama/ollama/blob/main/docs/linux.md> |
| **Windows** | Download and run `OllamaSetup.exe` from <https://ollama.com/download/windows> |

Check the installation with `ollama --version`.

### 1.2 Download the model

```bash
ollama pull llama3.1:8b          # about 4.9 GB; runs on a laptop with 8 GB of free memory (a GPU helps)
```

### 1.3 Start the local inference server

The macOS and Windows apps, and the Linux service, start the server automatically. Otherwise, start it in a separate terminal:

```bash
ollama serve                     # listens on http://localhost:11434
```

If `ollama serve` reports that the address is already in use, the server is already running.

**Context length.** VISTA's mapping prompts are up to about 19,000 characters (roughly 5,000 tokens), and the self-verification prompt adds the first answer. Ollama chooses a default context length from your hardware (4k, 32k or 256k tokens), and a 4k context truncates prompts. Start the server with a larger context if your memory allows:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ollama serve                       # macOS / Linux
$env:OLLAMA_CONTEXT_LENGTH="32768"; ollama serve               # Windows PowerShell
```

If the Ollama app is already running, quit it first, so that this server is the one on port 11434.

Check that the server answers through its OpenAI-compatible endpoint, which VISTA uses:

```bash
curl http://localhost:11434/v1/models
```

### 1.4 Clone VISTA

```bash
git clone https://github.com/utpoln/vista.git
cd vista
```

### 1.5 Install the Python dependencies

Python 3.10 or newer is required; the reported results were produced with Python 3.12.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt          # exact versions used for the paper
pip install -e ".[dev]"
pytest -q                                # offline; no LLM or network needed
```

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e ".[dev]"
pytest -q
```

The remaining commands assume the virtual environment is active and the current folder is `vista`.

### 1.6 Configure VISTA to use Ollama

Ollama is the default backend, so nothing needs to be configured. The settings are in [`vista_backends/backends.yaml`](vista_backends/backends.yaml):

| Setting | Default |
|---|---|
| Endpoint | `http://localhost:11434/v1` (Ollama's OpenAI-compatible API) |
| API key | none |
| Default model | `llama3.1:8b` |
| Response cache | `experiments/raw_outputs/ollama_cache/` |

Check the connection and which models are available. This makes no generation request:

```bash
python -m vista_backends check
```

```text
backend: ollama  url: http://localhost:11434/v1
  llama3.1:8b            as llama3.1:8b            available
  mistral-small:22b      as mistral-small:22b      missing  ->  ollama pull mistral-small:22b
  openai/gpt-oss-120b    as gpt-oss:120b           missing  ->  ollama pull gpt-oss:120b
default model available
```

To use Ollama on another machine, for example a GPU server, set `VISTA_BASE_URL=http://<host>:11434/v1` or pass `--base-url`. On that machine, start the server with `OLLAMA_HOST=0.0.0.0 ollama serve`.

### 1.7 Offline example: VISTA without any LLM

VISTA's validation layer is deterministic and needs no model, network or key. Two examples show it.

`examples/quickstart.py` validates three hand-written proposals for the AI4I 2020 schema:

```bash
python examples/quickstart.py
```

```text
'Process temperature'        [{'op': 'identity'}] -> ACCEPT_REPAIRED  final=Process temperature {'ops': [{'op': 'convert', 'from': 'kelvin', 'to': 'degC'}]} repair=conversion
'Process temperature'        [{'op': 'convert', 'from': 'K', 'to': 'degC'}] -> ACCEPT           final=Process temperature {'ops': [{'op': 'convert', 'from': 'K', 'to': 'degC'}]} repair=None
'Room temperature'           [{'op': 'identity'}] -> REJECT           final=None None repair=None
```

(The script also prints, under each line, every constraint outcome and the reasons; for the third proposal, the source column does not exist.)

`examples/offline_validation.py` has a lexical name matcher propose mappings for all public confirmatory pairs. VISTA v2 then validates every proposal, and each mapping is executed on held-out rows and scored:

```bash
python examples/offline_validation.py
```

```text
21 schema pairs, 230 target decisions (no LLM, no network)

                      silent error rate  completeness
lexical alone                     0.404         0.271
lexical + VISTA v2                0.057         0.367

VISTA v2 outcomes: ABSTAIN 32, ACCEPT 46, ACCEPT_REPAIRED 32, NO_MATCH 89, REJECT 31
```

The output is identical on every run. The totals are illustrative, not the paper's confirmatory metrics; those use the LLM proposers and documentation-determined targets (Section 14).

### 1.8 Complete example with a local LLM

`examples/ollama_example.py` asks Llama 3.1 8B (through Ollama) to map the AI4I 2020 schema to MTConnect targets. VISTA v2 then validates each proposal. The script executes both versions on the sample rows and compares them with the reference:

```bash
python examples/ollama_example.py                       # default: --model llama3.1:8b --pair B_ai4i
```

The output has this form (the proposals depend on the model and its build):

```text
Asking llama3.1:8b on ollama (http://localhost:11434/v1) to map 11 source columns to 10 MTConnect targets ...
target                             LLM proposal                             VISTA v2         note
Process/Temperature                Process temperature ['identity']         ACCEPT_REPAIRED  conversion repair -> ['convert kelvin->degC']
...
                        wrong values written    correct values (of 7 required)
LLM alone                                  .                                 .
LLM + VISTA v2                             .                                 .
```

The response is cached, so running the script again makes no new request. A first request can take one to several minutes on a CPU.

### 1.9 Run the evaluation pipeline

**1. Request mapping proposals.** For each schema pair this sends a mapping request and, if the answer parses, a self-verification request. Responses are cached, so an interrupted run can simply be restarted.

```bash
python -m vista_backends infer --pairs S:fresh --run local_S          # 12 synthetic pairs, 24 requests
python -m vista_backends infer --pairs I:fresh --run local_I          # the 9 public industrial pairs
```

Options:
- `--models` takes study model identifiers from `configs/models.yaml`, separated by commas (default `llama3.1:8b`).
- `--workers` sets the number of parallel requests (default 1).
- `--timeout` sets the seconds allowed per request (default 600).

A manifest of every request is written to `experiments/logs/<run>_manifest.jsonl`.

**2. Score VISTA and every baseline** on the cached responses. This step is offline:

```bash
mkdir -p out
python -m vista_backends evaluate --pairs "I:fresh,S:fresh" --posthoc --out out/v1.csv
python -m vista_backends evaluate --pairs "I:fresh,S:fresh" --v2 --out out/v2.csv
```

`evaluate` runs the study's `scripts/evaluate.py` on the Ollama cache:
- It sets `VISTA_VERSION=2` for `--v2`.
- It uses `--models llama3.1:8b` unless you pass `--models`.
- It skips the embedding baseline, which needs MindRouter's embedding model.

Other `scripts/evaluate.py` options are passed through.

The command prints the number of decision rows and of failures. Failures are listed in `out/v2_failures.csv`. If the optional `valentine` package is not installed, every pair lists a `cupid` failure: the Cupid baseline is skipped, and nothing else is affected. Install it with `pip install -e ".[baselines]"`.

**3. Analyse** with the frozen confirmatory analysis, labelled as exploratory:

```bash
python analysis/confirmatory_v2.py --v1 out/v1.csv --v2 out/v2.csv --scopes "I,S" --proposer llm \
    --label exploratory --clusters data/fresh/industrial/clusters.json --out out/analysis
```

Results are in `out/analysis/`: `summary.csv`, `primary_hypotheses.csv`, `break_even.csv` and others. A run with one local model is **not** the paper's confirmatory test. That test pooled three models, served by MindRouter, on all 12 industrial pairs.

### 1.10 What has and has not been tested

**Tested offline** (`tests/test_backends.py`, using a mock server that imitates Ollama's OpenAI-compatible API):
- the request format: endpoint, model name, parameters, and no API key;
- model-name mapping (for example `openai/gpt-oss-120b` → `gpt-oss:120b`);
- caching under the study's cache key, read unchanged by `scripts/evaluate.py`;
- error messages for a stopped server, a model that has not been pulled, empty answers and server errors;
- the `check` command;
- the complete example;
- the `infer` → `evaluate` command line.

**Not tested:**
- **This adapter has not been run against a live Ollama server.** No new inference was run for this release.
- Whether each local model produces parseable answers at a given context length, and how long requests take on given hardware.

Please report problems in the repository's issue tracker.

### 1.11 Larger models (optional)

The paper evaluated three open-weight models. Two besides Llama 3.1 8B can also be run through Ollama if your hardware allows:

| Study model (`--models`) | Ollama model | Download | Memory needed (rough guide) |
|---|---|---|---|
| `llama3.1:8b` (default) | `llama3.1:8b` | 4.9 GB | about 8 GB |
| `mistral-small:22b` | `mistral-small:22b` | 13 GB | about 16–24 GB |
| `openai/gpt-oss-120b` | `gpt-oss:120b` | 65 GB | about 80 GB of GPU or unified memory |

Sizes are from the Ollama library as of December 2026; memory needs depend on context length and quantization. Model weights are not part of this repository: each model comes from Ollama under its own licence, which `ollama show <model> --license` displays.

```bash
ollama pull mistral-small:22b
ollama pull gpt-oss:120b
python -m vista_backends infer --pairs S:fresh --models "llama3.1:8b,mistral-small:22b,openai/gpt-oss-120b" --run local3
python -m vista_backends evaluate --pairs "I:fresh,S:fresh" --v2 --models "llama3.1:8b,mistral-small:22b,openai/gpt-oss-120b" --out out/v2.csv
```

The study model identifiers stay the same on every backend: they key the response cache and select the study's generation parameters from `configs/models.yaml` (temperature 0, at most 6,000 output tokens, `reasoning_effort: low` for gpt-oss). Whether Ollama honours `reasoning_effort` depends on its version.

### 1.12 Local results will differ from the paper

Expect different numbers from local inference, for several reasons:
- **Model builds and quantization:** Ollama's models are quantized builds (for example 4-bit), which may differ from the builds MindRouter served.
- **Inference engine and settings:** numerical kernels, batching and hardware differ, and temperature 0 does not guarantee identical output across engines.
- **Context length:** truncated prompts change the answers.
- **Model updates:** a model name can point to a newer build later.

VISTA's own decisions are deterministic for a given proposal. Differences come from the LLM proposals, not from VISTA. The paper's numbers can be recomputed exactly only from the original cached MindRouter responses (Section 15).

## 2. Alternative inference backends

### MindRouter (institutional access; used for the paper)

[MindRouter](https://mindrouter.ai) is an open-source institutional LLM inference gateway developed at the University of Idaho. All of the manuscript's LLM experiments ran through it. It requires a University of Idaho account. The key is read at run time from `$MINDROUTER_API_KEY` or `~/.mindrouter_key` and is never written to disk by the code.

```bash
export MINDROUTER_API_KEY=...                    # your own credential
python -m vista_backends check --backend mindrouter
python -m vista_backends infer --backend mindrouter --pairs S:fresh --models "openai/gpt-oss-120b,mistral-small:22b,llama3.1:8b" --run mr_S
python -m vista_backends evaluate --backend mindrouter --pairs "I:fresh,S:fresh" --v2 --no-embedding \
    --models "openai/gpt-oss-120b,mistral-small:22b,llama3.1:8b" --out out/v2.csv
```

The study's original scripts (`scripts/run_inference.py`, then `scripts/evaluate.py`) also remain unchanged. They use MindRouter directly and the cache folder `experiments/raw_outputs/llm_cache/`. MindRouter also serves the embedding baseline (`Qwen/Qwen3-Embedding-8B`); with the default backend, that baseline is skipped.

### Any other OpenAI-compatible server

Examples include vLLM, llama.cpp's server and LM Studio. Add an entry to `vista_backends/backends.yaml`: the URL, `auth: none`, and a mapping from study model identifiers to the server's model names. Or point the Ollama entry at the server with `--base-url`. Servers that require a key are not supported by the adapter beyond MindRouter.

## 3. Overview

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

## 4. Research motivation

In industrial integration, a missing value is usually cheaper than a wrong one. A wrong value propagates silently into analytics, control or reporting, whereas an abstention can be routed to a domain expert. VISTA trades completeness for fewer silently wrong values. The evaluation measures that trade-off explicitly; it does not hide it.

## 5. Architecture

![VISTA v2 architecture](docs/figures/vista_architecture.png)

VISTA v2 is a deterministic validation layer between any mapping proposer (an LLM or a schema matcher) and the integration pipeline. It calls no LLM and never executes model-generated code: the transformation τ is interpreted in a restricted language. A proposal without a source (s = ∅) is answered NO_MATCH first. Every other candidate m = (t, s, τ) passes an applicability gate (a target without annotation or unit is passed through: an existing source is accepted unchanged, a non-existent one rejected), is profiled, and is checked against ten typed constraints (SAT / VIOL / UNK, with NA as a separate status) and the target's evidence obligations. At most one bounded repair is applied and re-evaluated once: unit conversion or reduction when only C3, C8 or C9 fails (never gauge↔absolute), or, after a non-existent source or a non-repairable violation, a unique alternative source in a second pass with fixed source reservation. Only ACCEPT and ACCEPT_REPAIRED write values; REJECT, ABSTAIN (with the unmet obligation) and NO_MATCH write nothing. Vector versions and the TikZ source: [`docs/figures/`](docs/figures/).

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
| `inference/` | prompts and the study's cached MindRouter client (used only for new inference runs) |
| `vista_backends/` (outside `src/`) | inference backends: Ollama (default) or MindRouter; not part of the frozen code |

## 6. Main technical contributions

None of the individual ingredients is new: three-valued logic with unknown values, units-of-measure checking, constraint-based mapping verification and abstention are all established. The contribution is their combination for *executable* LLM-generated mappings to industrial information models, together with its prospective test:
- a formal model of three-valued semantic validation with typed constraints, evidence obligations, a decision function and conditional guarantees with stated limits;
- an implementation with bounded repair and a restricted, interpreted transformation language that wraps any proposer;
- an evaluation protocol that scores *executed* mappings on held-out instance rows (transformation-aware correctness, silent error rate, selective risk, completeness) with cluster-aware statistics;
- a prospectively specified confirmatory evaluation on unseen industrial and synthetic data.

## 7. Installation

See [Section 1.5](#15-install-the-python-dependencies). `requirements.txt` lists the exact versions used for the reported results; add `pip install -e ".[baselines]"` for the Valentine/Cupid baselines.

## 8. Validating a mapping in Python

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
'Process temperature'        [{'op': 'identity'}] -> ACCEPT_REPAIRED  final=Process temperature {'ops': [{'op': 'convert', 'from': 'kelvin', 'to': 'degC'}]} repair=conversion
'Process temperature'        [{'op': 'convert', 'from': 'K', 'to': 'degC'}] -> ACCEPT           final=Process temperature {'ops': [{'op': 'convert', 'from': 'K', 'to': 'degC'}]} repair=None
'Room temperature'           [{'op': 'identity'}] -> REJECT           final=None None repair=None
```

VISTA v2 = `VistaConfig.v2()` **and** `VISTA_VERSION=2`; the environment variable selects the corrected unit parser process-wide. The default `VistaConfig()` without the variable is VISTA v1. The script also prints every constraint outcome. For example, `C5_aggregation` is `UNK` because the source aggregation is undocumented; C5 is not an obligation for this instantaneous target, so it does not block.

## 9. Semantic constraints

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

## 10. Supported transformations

A program τ is a sequence of operations applied left to right:

| Operation | Meaning |
|---|---|
| `identity` | copy |
| `linear(a, b)` | a·x + b |
| `convert(u → u')` | unit conversion via Pint and VISTA's unit vocabulary |
| `reduce(f)` | array → scalar, f ∈ {mean, max, min, sum, median, rms, first, last} |
| `cast(k)` | integer (by rounding), float or string |

Conversion repair builds `convert ∘ reduce`: the reduction is applied first. Gauge↔absolute conversions are never repaired.

## 11. Repository structure

```
src/vista/          implementation (frozen v2 code)
configs/, prompts/  model list, inference parameters, prompts (frozen)
tests/              unit and regression tests
examples/           quickstart.py, offline_validation.py (no LLM), ollama_example.py (local LLM)
vista_backends/     inference backends (Ollama default, MindRouter optional); outside the frozen code
scripts/            dataset acquisition/reconstruction, evaluation, the study's MindRouter inference script, figures/tables
analysis/           statistical analyses (confirmatory_v2.py = frozen confirmatory analysis)
data/               processed datasets, references, manifests, licences (see DATA_AVAILABILITY.md)
results/            aggregate results (summaries, tests, CIs, per-cluster counts, figures, tables)
final_validation/   frozen protocol, amendments, dataset manifests, checksums, statistical reports
experiments/        frozen development-study protocol and checksums
```

## 12. Experimental datasets

| Dataset | Content | Role |
|---|---|---|
| A | 6 Valentine benchmark pairs (+5 fresh) | development; no-harm check on generic relational matching |
| B | 8 public industrial datasets mapped to MTConnect 2.7 (UCI, NASA C-MAPSS) | development |
| C | synthetic stress tests, 12 semantic categories | development |
| **I** | **12 unseen public industrial schema pairs, 10 independent clusters, mapped to MTConnect 2.7** | **confirmatory** |
| **S** | **independently authored synthetic pairs** | **confirmatory** |

Dataset I sources: SKAB, CIRA pump, Kelmarsh wind farm (3 pairs, one cluster), LBNL FDD (simulated), Petrobras 3W, Cranfield PRONTO, HAI 21.03, PreDist, CFAA machine tool and Soliterm. Provenance and licences are in `final_validation/EXPANDED_DATASET_I_MANIFEST.md` and `THIRD_PARTY_NOTICES.md`.

The Dataset I references were derived from provider documentation under pre-specified rules by the AI research assistant that built VISTA, and spot-checked by the author. **They are not independently annotated, expert-validated or adjudicated.**

## 13. Evaluation methodology

- Mappings are scored by **executing** them on held-out instance rows.
- **Silent error rate:** wrong values written ÷ decisions.
- **Completeness:** correct values ÷ decisions whose reference requires a value.
- Units of inference are independent **clusters** (schema-pair families).
- Primary tests: an exact two-sided cluster sign-flip test on wrong-value counts, with Holm adjustment over four tests.
- Confidence intervals: 95 % cluster-bootstrap percentile intervals (10 000 resamples).
- The protocol, code, hypotheses and analysis were frozen **internally** (dated, checksummed documents and git tags) before the confirmatory data were built. They were **not** deposited in a public registry, so the study is *prospectively specified*, not publicly preregistered.
- Three open-weight LLM proposers (gpt-oss-120b, Mistral-Small-22B, Llama-3.1-8B) served through MindRouter, temperature 0, single run.

## 14. Main confirmatory results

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

## 15. Reproduction

See [REPRODUCIBILITY.md](REPRODUCIBILITY.md). In short, there are three levels:
1. **Public, exact:** recompute the four confirmatory hypothesis tests from the published cluster-level counts:
   `python analysis/tests_from_cluster_counts.py`. This reproduces the p-values and Holm adjustments exactly.
2. **Public, re-run:** rebuild datasets and run the full pipeline with **newly generated** model responses, by default from a local Ollama server (Section 1.9), or through MindRouter or another OpenAI-compatible endpoint. Results need not match the original ones (Section 1.12).
3. **Exact offline reproduction from the original cached responses.** This needs the local reproducibility artifact, which contains the MindRouter response cache and is **not** publicly redistributed (see below).

## 16. Known limitations

See [LIMITATIONS.md](LIMITATIONS.md). In brief:
- The guarantees are conditional on faithful profile extraction and an adequate unit oracle.
- C3 checks approximate numerical agreement on probe values, not equivalence; logarithmic units (dB) are not handled correctly.
- Reductions are checked only by kind.
- Acceptance means *compatibility on the modelled dimensions*, not semantic correctness.
- The industrial references are documentation-derived by an AI assistant.
- There are only ten industrial clusters.

## 17. Data and model-output availability

See [DATA_AVAILABILITY.md](DATA_AVAILABILITY.md).
- **Public here:** code, synthetic datasets, processed industrial pairs from sources licensed for redistribution (with attribution), documentation-derived references for those pairs, manifests, checksums, protocols and aggregate results.
- **Not public:**
  - raw cached LLM responses and decision-level model outputs, pending clarification of redistribution permissions for MindRouter outputs;
  - full third-party raw data, which acquisition scripts re-fetch;
  - three Dataset I pairs (I_01, I_09, I_12) with unresolved redistribution terms, for which reconstruction scripts and checksums are provided.

## 18. Citation

See [CITATION.cff](CITATION.cff). The manuscript is unpublished; no DOI exists yet. Please cite the repository and, once published, the article.

## 19. Author and contact

Kallol Naha, Department of Computer Science, University of Idaho, Moscow, Idaho, USA. naha7197@vandals.uidaho.edu

## 20. MindRouter acknowledgment

All LLM inference for the manuscript was conducted through **MindRouter**, an open-source institutional LLM inference gateway developed at the University of Idaho (<https://mindrouter.ai>). The author gratefully acknowledges the University of Idaho for providing access to the MindRouter inference infrastructure. This access was computing infrastructure, not research funding, and MindRouter's providers did not review or endorse these findings. VISTA does not depend on MindRouter; the public default backend is a local Ollama server (Section 1).

> Sheneman, L. (2026). MindRouter: Open-source LLM inference gateway for institutional AI sovereignty. In *Proceedings of the Practice and Experience in Advanced Research Computing 2026: Resilient Roots + Empowered Communities* (PEARC '26), pp. 54:1–54:4. Association for Computing Machinery. https://doi.org/10.1145/3785462.3815861

## 21. Licensing

- **Original VISTA code and documentation:** no licence has been granted yet. The licence is pending the author's confirmation that no institutional intellectual-property restriction applies; see [LICENSING_STATUS.md](LICENSING_STATUS.md). Until a licence file is added, default copyright applies: you may view and fork the code on GitHub, but no other rights are granted.
- **Third-party material:** this includes derived dataset files and the MTConnect XSDs. It stays under its own licences (CC BY 4.0, Apache-2.0, U.S. Government work) as listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Any future VISTA software licence will not apply to it.
