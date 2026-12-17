# Formal claims: final audit (2026-12-16)

**Scope:** the formal statements of the main text (Section 3.3–3.5) and Online Resource 1, Section S3 ("Formal properties, proofs and complexity").
**Reference implementation:** frozen VISTA v2, git tag `v2-freeze` (89ab0d5). The working tree is identical to the tag for `src/`, `prompts/` and `configs/`.
**Rule followed:** where a claim did not hold for the implementation, the claim was narrowed. The implementation was not changed.

## 1. Code facts the claims rest on (verified by reading the code)

| Item | Frozen v2 behaviour | Source |
|---|---|---|
| Transform language | The program is a sequence of ops applied left to right. Allowed ops: `identity`, `reduce` (mean/avg, max, min, sum, last, first, median, rms), `linear` (scale, offset), `convert` (unit → unit), `cast` (int by rounding, float, string). | `transform.py` |
| Numeric part ν(τ) | Only the identity, linear and convert ops; reductions and casts are removed. | `transform.py: numeric_part` |
| C3 probes | At most 8 sample values (an array sample contributes its first 3 elements), followed by 1, 10 and 100. | `constraints.py` (C3) |
| C3 tolerance | `np.allclose(rtol=2e-3, atol=1e-6·(1+max\|expected\|))` → SAT, else VIOL. A malformed or non-executable program gives VIOL. An unknown unit gives UNK. If the dimensionality differs, C3 is NA and C2 is VIOL. If the target is not a quantity, linear/convert ops give VIOL; a program without them gives NA. | `constraints.py` |
| Obligations | C1 always. Quantity targets: C2 and C3; C4 if the target has a pressure reference; C5 if the target statistic is not instantaneous. Identifiers: C6. Timestamps: C7. | `engine.py` |
| Unmet obligations | Only obligations whose outcome is UNK. NA is never unmet. | `engine.py: _unmet` |
| Repair | REPAIRABLE = {C3, C8, C9}. Conversion repair builds `[reduce(stat), convert or identity]`, so the reduction comes first. Gauge↔absolute is never repaired. | `repair/repair.py` |
| Alternative repair (v2) | Two passes. Pass 1 decides every proposal without alternative repair and reserves the sources it emits. Pass 2 revisits hard rejections against that fixed reservation set. A candidate qualifies if it has no VIOL, no unmet obligation, and C4/C10 are not UNK. A unique qualifying candidate is required. A column claimed by several targets is withdrawn for all of them. | `engine.py` |
| Applicability gate (v2) | A target without category/type/subtype/statistic/unit bypasses validation. It never fired on the confirmatory data (309 targets, 0 out of scope). | `engine.py`, checked on the data |
| v1 vs v2 | v1 has no gate, no angle rule and repairs sequentially. Constraints, obligations, profiles, repair programs and tolerance are identical. | `VistaConfig.v1/v2` |

## 2. Claims corrected

| # | Previous claim / omission | Problem | Final statement |
|---|---|---|---|
| F1 | "Rejections are sound" (unqualified). | A rejection refutes only the proposed candidate. Alternative repair inspects at most the proposer's alternatives and the 3 most similar lexical candidates, and requires a unique qualifier. | Property 2: *violation ≠ rejection correctness*. A concrete counterexample is given in S3. |
| F2 | Implicit claim that C3 SAT means the transformation is correct for affine conversions. | The tolerance is non-zero. Agreement at the probes bounds the deviation only between the extreme probes. A scale error below 0.2% (e.g. `linear(1.001, 0)`) is accepted. | Property 3(a): approximate agreement within tolerance, not equivalence. The affine bound is proved in S3. |
| F3 | No restriction on unit classes. | Pint parses `dB`, `dBm`, `decibel` and `neper` as logarithmic units. VISTA maps MTConnect DECIBEL to *dimensionless*, so `conv` is 10^(x/10). That rejects a correct identity mapping, and repair would write a wrong value (oracle adequacy fails). | Property 3(b) states the limitation. **Data check:** all 1456 unit annotations of Datasets A, B, C, I and S were scanned with Pint's converter type, and none is logarithmic, so no reported result is affected. |
| F4 | Reductions were described as if C3 checked them. | C3 removes reductions. C5/C8 compare only the reduction *kind*. Sum and RMS do not commute with offset conversions. | Property 3(c), with the commutation table in S3. |
| F5 | Casts not discussed. | Casts are outside ν(τ); rounding agrees with identity on integer probes. | Property 3(d). |
| F6 | ACCEPT read as "semantically correct". | ACCEPT shows only that no applicable constraint is violated and every obligation is SAT. Two dimensionally identical sensors at different locations satisfy the same constraints. | Property 4: compatibility on the modelled dimensions, not correctness. |
| F7 | Repair notation τ' = reduce∘convert. | The code applies the reduction first. | τ' = convert∘reduce_f ("applied first"). |
| F8 | SAT/VIOL/UNK/NA presented as four truth values. | NA is not a truth value: it marks a constraint that does not apply. | SAT/VIOL/UNK are truth values (following Codd's unknown); NA is an applicability status. The obligation argument is in S3 ("Outcomes"). |
| F9 | Heuristic profile components treated as faithful. | C1 sample-inferred datatypes; "numeric column without unit ⇒ quantity"; "consecutive integers ⇒ local counter"; negative ⇒ non-absolute pressure (differential pressure is also non-absolute). | Listed as evidence, not proof (Property 1, Limits). |
| F10 | Order independence asserted generically. | This holds only for v2 two-pass repair. v1 is sequential, and reversing the target order changed 6 of 3936 development decisions. | Property 5 in S3, with the proof sketch and the 24-permutation test. |

## 3. Claims verified as stated

- **Violation soundness under profile faithfulness** for C2, C4–C8 and C10: each VIOL negates a necessary condition on one dimension. C9 evaluates the full program.
- **C3 VIOL needs no assumption about the form of the conversion:** the statement is pointwise.
- **NA never blocks:** within O(t), an obligation can be NA only for C3 when C2 is VIOL. That mapping is already rejected.
- **Linear complexity** in the schema sizes (S3, Complexity; unchanged).
- **Decision function = code:** step 0 gate, steps 1–5, two-pass alternative repair and the v2 angle rule (UNK for revolution-versus-reciprocal-time).

## 4. Not changed

The implementation, prompts, configuration, data, references, hypotheses and all frozen results. The log-unit limitation is documented, not fixed, because a fix would be algorithm development.
