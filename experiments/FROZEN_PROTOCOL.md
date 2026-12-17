# Frozen Evaluation Protocol (frozen 2026-12-15, before any held-out inference)

Checksums of every dataset, reference, prompt, config and source file: experiments/FROZEN_CHECKSUMS.sha256
(git tag `protocol-freeze`).

- **Held-out pairs** (`load_pairs("test")`): Dataset A 6 Valentine pairs (126 decisions); Dataset B 6 held-out
  families ccpp, gasturbine, naval, metropt3, steel, cmapss (54 decisions); Dataset C 40 synthetic test pairs
  with the TEST lexicon and TEST domains (312 decisions). Total 492 held-out decisions in 52 pairs.
- Development/pilot data never used for evaluation: B families ai4i, hydraulic; C dev (10) and pilot (6) pairs.
- **Models**: configs/models.yaml (8 models). Temperature 0, max_tokens 6000; reasoning_effort=low for gpt-oss-120b and qwen3.5-122b.
- **Prompts**: prompts/system_v1.txt, map_v1.txt, verify_v1.txt.
- **Methods**: B1 exact; B2 lexical (thr 0.42), embedding Qwen3-Embedding-8B (thr 0.32), Valentine Cupid (thr 0.20);
  B3 direct LLM; B4 LLM self-verification (checklist prompt); B5 two-valued validator over B3;
  B6 VISTA without repair; B7 VISTA (default VistaConfig). Supplementary: VISTA over B4, over lexical, over embedding.
  Ablations over B3: closed-world, no obligations, no conversion repair, no alternative repair, minus each of C1–C10.
- **Primary endpoints** (per method x model, decision level): silent error rate (emitted & incorrect / N),
  accuracy (correct / N), coverage, selective risk, transformation-aware precision/recall/F1, downstream cell error rate.
- **Primary comparison**: B7 vs B3 and B7 vs B4 (paired, same decisions), and B7 vs B5.
- **Statistics**: 95% CIs by cluster bootstrap over schema pairs (10 000 resamples, seed 20261215) with models
  resampled jointly within a pair; paired differences; two-sided cluster sign-flip permutation test on
  pair-level mean differences (10 000 permutations) per model; Holm correction across models within each comparison.
  Results reported per dataset (A, B, C) and pooled B+C; Dataset A analysed as a no-harm check.
- **Failure handling**: unparseable/failed map responses => all targets 'no output' for B3 (counted, not dropped);
  failed verification => B4 falls back to the B3 mapping (counted).
- **Repeatability**: 2 extra repeats (temperature 0) for 2 models on B+C test pairs to quantify nondeterminism.
