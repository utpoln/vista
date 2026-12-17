"""Metric reconciliation on the existing held-out decisions (T1/T2 files; v1 only). Writes results/metric_reconciliation/.

1. Why cell 'wrong per expected' and value completeness can sum to more than 1 (population mismatch).
2. Mutually exclusive decision and cell decompositions (decomposition.py).
3. Scoring of rejected, abstained and no-output decisions.
4. Selective risk: conventional (wrong/written) vs the earlier definition (wrong/committed).
5. Matched value-writing coverage: LLM confidence thresholding (pooled and per model) and B8 thresholding.
6. Cost model: disjointness of the terms, and an alternative cost definition.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vista.evaluation.decomposition import (decision_categories, cell_categories, summary, no_output_rows,  # noqa: E402
                                            break_even_ratio)

OUT = ROOT / "results/metric_reconciliation"
OUT.mkdir(parents=True, exist_ok=True)
P = ROOT / "experiments/processed_outputs/posthoc_pint.csv"
FAIL = ROOT / "experiments/processed_outputs/posthoc_pint_failures.csv"
METH = {"llm": "Direct LLM (B3)", "llm+tv_pass_norepair": "B8- (no repair)", "llm+tv_pass": "B8 two-valued",
        "llm+vista": "VISTA v1"}
SCOPES = {"B": ["B"], "C": ["C"], "B+C": ["B", "C"]}

d = pd.read_csv(P, low_memory=False)
d = d[~d.method.str.contains("#r") & d.dataset.isin(["B", "C"]) & d.method.isin(METH)].copy()
for c in ["emitted", "correct", "gold_has_match", "committed"]:
    d[c] = d[c].astype(str).eq("True")
fails = pd.read_csv(FAIL)
d["no_output"] = no_output_rows(d, fails)
out = {}

# 1+2: decomposition and the population mismatch
rows = []
for sc, ds in SCOPES.items():
    for m, lab in METH.items():
        x = d[d.dataset.isin(ds) & (d.method == m)]
        s = summary(x)
        cc = cell_categories(x)
        old_wrong_per_expected = x.cells_wrong.sum() / x.cells_expected.sum()        # as reported (numerator includes spurious)
        old_completeness_cells = cc.cell_correct.sum() / cc.cell_expected.sum()
        rows.append({"scope": sc, "method": lab, "decisions": s["decisions"],
                     **{k: s[k] for k in s if k.startswith("share_")},
                     "silent_error_rate": s["silent_error_rate"], "selective_risk_conventional": s["selective_risk"],
                     "selective_risk_old_(wrong/committed)": (x.emitted & ~x.correct).sum() / x.committed.sum(),
                     "value_coverage": s["value_coverage"], "value_completeness": s["value_completeness"],
                     "accuracy": s["accuracy"],
                     "OLD_cells_wrong_per_expected_(incl_spurious)": old_wrong_per_expected,
                     "OLD_sum_with_cell_completeness": old_wrong_per_expected + old_completeness_cells,
                     "cell_correct_per_expected": s["cell_correct_per_expected"],
                     "cell_wrong_required_per_expected": s["cell_wrong_required_per_expected"],
                     "cell_missing_per_expected": s["cell_missing_per_expected"],
                     "cell_spurious_per_expected": s["cell_spurious_per_expected"],
                     **{f"{k}": s[k] for k in s if k.endswith("_per_total")}})
dec = pd.DataFrame(rows)
dec.to_csv(OUT / "decomposition.csv", index=False)

# 3: scoring of non-written outcomes and no output
rows = []
for m, lab in METH.items():
    x = d[d.method == m]
    for oc in ["REJECT", "NO_MATCH", "ABSTAIN"]:
        y = x[x.outcome == oc]
        rows.append({"method": lab, "outcome": oc, "n": len(y), "on_required_target": int(y.gold_has_match.sum()),
                     "on_nonmatch_target": int((~y.gold_has_match).sum()), "scored_correct": int(y.correct.sum()),
                     "of_which_no_output": int(y.no_output.sum()),
                     "no_output_scored_correct": int((y.no_output & y.correct).sum())})
sc_tab = pd.DataFrame(rows)
sc_tab.to_csv(OUT / "outcome_scoring.csv", index=False)
rows = []
for sc, ds in SCOPES.items():
    for m, lab in METH.items():
        x = d[d.dataset.isin(ds) & (d.method == m)]
        acc_old = x.correct.mean(); acc_new = (x.correct & ~x.no_output).mean()
        rows.append({"scope": sc, "method": lab, "no_output_decisions": int(x.no_output.sum()),
                     "accuracy_as_reported": acc_old, "accuracy_no_output_incorrect": acc_new,
                     "silent_unchanged": True})
nooutput = pd.DataFrame(rows)
nooutput.to_csv(OUT / "no_output_rescoring.csv", index=False)

# 5: matched value-writing coverage. Operating points of "write only if confidence >= c", from the
# highest threshold down, plus the origin (write nothing). Linear interpolation between adjacent points equals,
# in expectation, randomised tie-breaking at the boundary threshold, so coverage can be matched exactly.
def curve(x: pd.DataFrame):
    conf = x.confidence.fillna(0).values; E = x.emitted.values; W = E & ~x.correct.values
    pts = [(0, 0, 0)]
    for c in np.unique(conf)[::-1]:
        keep = conf >= c
        pts.append(((E & keep).sum(), (W & keep).sum(), keep.sum()))
    return np.array(pts, dtype=float), len(x)


def at_coverage(x: pd.DataFrame, target_cov: float):
    """(written, wrong) counts at exactly target_cov * n written values, by interpolation."""
    pts, n = curve(x)
    tw = target_cov * n
    wr, w = pts[:, 0], pts[:, 1]
    if tw >= wr[-1]:
        return wr[-1], w[-1], n, False          # cannot reach the target coverage
    return tw, float(np.interp(tw, wr, w)), n, True


rows = []
for sc, ds in SCOPES.items():
    v = d[d.dataset.isin(ds) & (d.method == "llm+vista")]
    vcov = v.emitted.mean(); vw = (v.emitted & ~v.correct).sum(); vs = vw / len(v); vsr = vw / v.emitted.sum()
    for base in ["llm", "llm+tv_pass"]:
        x = d[d.dataset.isin(ds) & (d.method == base)].sort_values(["model", "pair_id", "target"])
        wr, w, n, ok = at_coverage(x, vcov)
        rows.append({"scope": sc, "thresholded": METH[base], "mode": "pooled threshold (interpolated)", "target_cov(VISTA)": vcov,
                     "achieved_cov": wr / n, "silent": w / n, "selective_risk": w / wr if wr else np.nan, "reached": ok,
                     "VISTA_silent": vs, "VISTA_selective_risk": vsr})
        W_ = WR_ = N_ = 0; ok_all = True
        for mo, xm in x.groupby("model"):
            vm = v[v.model == mo]
            wr, w, n, ok = at_coverage(xm, vm.emitted.mean())
            W_ += w; WR_ += wr; N_ += n; ok_all &= ok
        rows.append({"scope": sc, "thresholded": METH[base], "mode": "per-model threshold (interpolated)", "target_cov(VISTA)": vcov,
                     "achieved_cov": WR_ / N_, "silent": W_ / N_, "selective_risk": W_ / WR_ if WR_ else np.nan, "reached": ok_all,
                     "VISTA_silent": vs, "VISTA_selective_risk": vsr})
matched = pd.DataFrame(rows)
matched.to_csv(OUT / "matched_coverage.csv", index=False)

# 6: cost model
rows = []
for sc, ds in SCOPES.items():
    ag = {}
    for m in METH:
        x = d[d.dataset.isin(ds) & (d.method == m)]
        dc = decision_categories(x)
        ag[m] = {"w": (dc.wrong_required | dc.spurious_write).mean(), "m": dc.missing_required.mean(),
                 "w_req": dc.wrong_required.mean()}
        assert not ((dc.wrong_required | dc.spurious_write) & dc.missing_required).any()
    for a_, b_ in [("llm+vista", "llm"), ("llm+vista", "llm+tv_pass"), ("llm+tv_pass", "llm")]:
        A, Bm = ag[a_], ag[b_]
        r1 = break_even_ratio(A["w"], A["m"], Bm["w"], Bm["m"])
        # alternative: a wrong value at a required target ALSO costs the missing correct value (c_w + c_m)
        r2 = break_even_ratio(A["w"], A["m"] + A["w_req"], Bm["w"], Bm["m"] + Bm["w_req"])
        rows.append({"scope": sc, "a": METH[a_], "b": METH[b_], "break_even_primary": r1,
                     "break_even_if_wrong_also_counts_missing": r2})
cost = pd.DataFrame(rows)
cost.to_csv(OUT / "cost_definitions.csv", index=False)

pd.set_option("display.width", 250)
print(dec[dec.scope == "B+C"][["method", "value_completeness", "OLD_cells_wrong_per_expected_(incl_spurious)", "OLD_sum_with_cell_completeness",
                                "cell_correct_per_expected", "cell_wrong_required_per_expected", "cell_missing_per_expected",
                                "cell_spurious_per_expected", "selective_risk_conventional", "selective_risk_old_(wrong/committed)"]].round(3).to_string())
print(sc_tab.to_string()); print(nooutput.round(4).to_string()); print(matched.round(4).to_string()); print(cost.round(2).to_string())
