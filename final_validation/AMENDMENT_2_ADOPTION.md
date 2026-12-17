# Amendment 2 adoption record (Path C: documentation-derived references for Dataset I)

**Status: ADOPTED by the researcher on 2026-12-15.** The record was prepared by the AI research assistant. The researcher approved the rev2 reference set and Amendment 2 in writing in the project session of 2026-12-15, and directed the assistant to record the decision below. The signature lines are the researcher's own text, transcribed verbatim.

Adopted: yes
Researcher: Kallol Naha
Date: December 15, 2026
Reference-SHA256: cff1d65841d02a625e6a51173e90db2433d594b85a78f6b4ce05cda8dffa9612

## 1. What is adopted

- **The rules (Amendment 2, proposed):**
  - `OBJECTIVE_GROUND_TRUTH_PROTOCOL.md`, rules R1–R10 and checks C0–C3. Tier 2 items are scored; Tier 3 items carry no reference and are excluded.
  - Addendum A (`AMENDMENT_2_ADDENDUM_A.md`): the NO_MATCH absence classes; the primary analysis keeps the 3 deliberately withheld cases; the pre-specified secondary sensitivity analysis drops them; the fixed disclosures.
- **The reference file:** `results/objective_reference/approved_rev2/reference_objective_179_scorer_format_rev2.json`, sha256 `cff1d65841d02a625e6a51173e90db2433d594b85a78f6b4ce05cda8dffa9612`. It covers 179 items:
  - 115 Tier 2 (83 MATCH, 32 NO_MATCH);
  - 64 Tier 3.
- **Clusters:** 10 independent clusters, all represented. Per-cluster Tier 2 sizes:
  - I_01: 4
  - I_02: 6
  - KELMARSH (I_03, I_04, I_06): 39
  - I_05: 14
  - I_07: 8
  - I_08: 8
  - I_09: 6
  - I_10: 10
  - I_11: 15
  - I_12: 5
- **Unchanged:**
  - the hypotheses H1-I, H2-I, H1-S and H2-S;
  - α = 0.05;
  - the cluster-level sign-flip tests;
  - the **four-hypothesis Holm family**;
  - metrics, models, prompts, settings, VISTA v2 (tag `v2-freeze`);
  - Datasets I and S (tag `fresh-data-freeze-r2`, `clusters.json`).
- **Secondary sensitivity analysis (Addendum A):** excludes I_03 `Turbine/Wattage.max`, I_03 `Rotor/RotaryVelocity.max` and I_06 `PhaseC/AmperageAC`, leaving 112 decisions and K_I = 10. It is reported next to the primary analysis, never in its place.

## 2. Researcher spot-check outcome

- **Sample:** 30 of the 122 original Tier 2 items (seed 20261215). The researcher decided each item with AI-assisted evidence review (`RESEARCHER_SPOTCHECK_COMPLETED.md`, `AMENDMENT_2_SPOTCHECK.csv`).
- **Result:** **28 Y, 2 N, 0 unresolved.** The two N items are case 1 (I_01 `Motor/Temperature`) and case 25 (I_09 `LCV01/Openness`).
- **Pre-set rule applied without modification:**
  - 0–1 N: adopt;
  - **2–3 N: adopt only after a full re-review whose changes are committed**;
  - ≥ 4 N (> 10%): do not adopt.
  - 2 of 30 (6.7%) is below the rejection threshold. The full re-review was done and its changes are committed.
- **For information:** the population reclassification rate after the re-review is 7 of 122 (5.7%).

## 3. Revision history of the reference

| Version | File (sha256) | Commit | Content |
|---|---|---|---|
| v0 (frozen, kept as audit history) | `results/objective_reference/reference_objective_179_scorer_format.json` (`24fa4150…5e31`) | a9279f4 | 122 Tier 2 (90 MATCH, 32 NO_MATCH), 57 Tier 3 |
| rev1 (proposal, not adopted) | `results/objective_reference/proposed_rev1/…PROPOSED_rev1.json` (`79aab482…a621`) | d77eaf1 | Full re-review: 6 proposed reclassifications to Tier 3; 5 retained items flagged |
| **rev2 (adopted 2026-12-15)** | `results/objective_reference/approved_rev2/reference_objective_179_scorer_format_rev2.json` (`cff1d658…9612`) | ecc26f7 | The researcher approved the 6. The 5 flagged items were retained only on conditions: 4 met them, the I_05 mixed-air damper did not and moved to Tier 3. Total: 7 reclassifications |

**rev2 reclassifications to Tier 3:**

| Item | Reason |
|---|---|
| I_01 `Motor/Temperature` | Sensor association not established |
| I_09 `LCV01/Openness`, `FCV01/Openness`, `FCV01/Openness.commanded` | Opening direction not documented |
| I_09 `HeatExchanger/Temperature.target` | The provider names two setpoint columns, B4002 and B4022 |
| I_10 `HeatMeter/VolumeFluid` | Accumulation not documented |
| I_05 `Damper/Openness` | The endpoint documentation concerns the outdoor-air damper, not the mixed-air damper |

Per-item evidence: `APPROVED_REFERENCE_REVISIONS.csv`.

## 4. Statistical power with the final references

Source: `results/objective_reference/approved_rev2/power_tier2_rev2.csv`. Same model and seed as `REVISED_STATISTICAL_POWER_REPORT.md`. Holm-adjusted power at the full development effect and nominal heterogeneity:

| Hypothesis | Power |
|---|---|
| H1-I | 0.999 |
| H2-I | 0.401 (under-powered, as pre-stated) |

## 5. Disclosures accepted by the researcher

1. The references are **documentation-derived**, prepared by the AI research assistant under pre-specified rules. The first author checked them, with AI-assisted evidence review, on a random sample of 30 items. They are not independently annotated, expert-validated or adjudicated.
2. The re-review of all 122 items was done by the same assistant.
3. NO_MATCH is defined relative to the supplied schema. Of the 32: 22 naturally absent, 7 documented but empty, 3 deliberately withheld.
4. Results apply to mappings documentable under the rules. Tier 3 items (64) are not scored.

## 6. Inference authorisation (as stated by the researcher, 2026-12-15)

- **MindRouter access:** The researcher is an active University of Idaho Ph.D. student until December 18, 2026, with existing MindRouter access for academic research. **No separate written authorisation has been obtained.** Inference relies on this existing institutional access. Context: the University's public MindRouter page states "Anyone with a Vandal account can sign in" (https://lib.uidaho.edu/datahub/mindrouter.html), and all inputs are public datasets. The page does not address API quotas or research-use approvals. Inference must be completed before December 18, 2026.
- **Planned usage:** 144 requests across 3 models (`gpt-oss-120b`, `mistral-small:22b`, `llama3.1:8b`), plus at most one streaming retry of failed requests.
- **The environment variable `VISTA_INFERENCE_AUTHORIZED=yes`** is set by the researcher only.
