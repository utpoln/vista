# Known limitations

## Method
- **Conditional guarantees.** A constraint violation is a proof only if the extracted profiles are faithful and the unit oracle (Pint plus VISTA's vocabulary) is adequate. Some profile components are heuristic:
  - datatypes inferred from samples;
  - "numeric column without unit ⇒ physical quantity";
  - "consecutive integers ⇒ local counter";
  - "negative values ⇒ non-absolute pressure".
- **Rejection ≠ no correct mapping.** Alternative repair inspects at most the proposer's alternatives and three lexical candidates, and it needs a unique qualifier.
- **Acceptance means compatibility, not correctness.** Two dimensionally identical sensors at different locations satisfy the same constraints.
- **C3 is approximate.** It compares the numeric part of a program with the unit oracle on at most 11 probe values, with a relative tolerance of 0.2 %. A scale error below 0.2 % is accepted.
- **Logarithmic units are not handled correctly.** Pint treats `dB`/`dBm` as logarithmic, while VISTA maps the MTConnect DECIBEL unit to dimensionless. VISTA would therefore reject a correct identity mapping and repair it wrongly. No dataset used here contains such units.
- **Reductions are checked only by kind.** Sum and RMS do not commute with offset conversions, and C3 does not detect a wrong order. Conversion repair always reduces first.
- **Not a general schema matcher.** On generic relational data (Valentine), the frozen VISTA abstained widely because its profiler treats numeric columns without units as quantities. The v2 applicability gate avoids this only by not validating such targets.

## Evaluation
- **References:**
  - The Dataset I references were derived from provider documentation by the AI assistant that built VISTA and the target schemas.
  - The author spot-checked them (30 of 122 items); two disagreements led to a full re-review by the same assistant.
  - They are **not** independently annotated, expert-validated or adjudicated, and no inter-annotator agreement exists.
- **Scope of scoring:** only the 115 documentation-determined decisions per model are scored. The 64 judgement-dependent decisions are not.
- **Statistical resolution:** there are 10 industrial clusters; the three Kelmarsh pairs (one provider, site and export system) form one of them. The exact test cannot reach p < 0.05 unless at least six clusters differ. H2 on industrial data is inconclusive.
- **Proposers:** three open-weight LLM proposers from one serving stack, single run at temperature 0; decoding was not fully deterministic.
- **Local inference:** the public default backend (Ollama) serves quantized model builds through a different engine than the study's. Its proposals, and so the metrics, will generally differ from the paper's. The adapter has been tested only against a mocked server, not against a live Ollama installation.
- **Synthetic data:** Dataset S was written by a model of the same family as the AI assistant that built VISTA.
- **Industrial data:**
  - All datasets are public research datasets, some of them simulated (LBNL, HAI hardware-in-the-loop).
  - There is one target standard (MTConnect 2.7) and only English documentation.
- **Development study:** it is development-informed. Dataset B's documentation was visible when the extractor was written.
- **Costs:** break-even ratios are estimates under a simplified linear cost model. The cost of resolving abstentions and downstream consequences were not measured.

Full discussion: Sections 3.5 and 8 of the manuscript, and `final_validation/FORMAL_CLAIMS_FINAL_AUDIT.md`.
