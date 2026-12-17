"""Post-hoc analyses of the correction round (evidence tier T2; see research/EVIDENCE_TIERS.md).

All results are computed from cached decisions; no model is called.
  * coverage/completeness decomposition with fixed denominators (decisions and expected cells)
  * cost-sensitive comparison over explicit wrong:missing cost ratios
  * baseline-fairness ladder (B5 -> full-strength two-valued -> VISTA) and incremental contributions
  * unit-semantics sensitivity (rotational frequency) and angle-ambiguity abstention
  * target-order dependence
  * Dataset B robustness: per family, per model, by evidence status, documented-only, focus-flag exclusions, LOFO
Outputs: results/posthoc/*.csv and results/posthoc/posthoc_numbers.json
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
B, SEED = int(os.environ.get("VISTA_BOOT", 10000)), 20261215
K = ["pair_id", "target", "model"]

LADDER = [  # (method, label, role)
    ("llm", "Direct LLM (B3)", "baseline"),
    ("llm_verify", "LLM self-verification (B4)", "baseline"),
    ("llm+b5", "Original two-valued gate (B5)", "baseline"),
    ("llm+tv_pass_norepair", "Full two-valued, unknown=pass, no repair", "baseline"),
    ("llm+tv_pass", "Full two-valued, unknown=pass (= closed-world ablation)", "baseline"),
    ("llm+tv_fail", "Full two-valued, unknown=fail", "baseline"),
    ("llm+vista_noobligations", "VISTA without obligations", "ablation"),
    ("llm+vista_norepair", "VISTA without repair (B6)", "vista"),
    ("llm+vista", "VISTA (B7)", "vista"),
]


def load(p) -> pd.DataFrame:
    d = pd.read_csv(p, low_memory=False)
    d = d[~d.method.str.contains("#r")]
    for c in ["emitted", "correct", "committed", "gold_has_match"]:
        d[c] = d[c].astype(str).str.lower().eq("true")
    for c in ["cells_emitted", "cells_wrong", "cells_expected", "cells_missing"]:
        d[c] = pd.to_numeric(d.get(c, 0), errors="coerce").fillna(0)
    return d


def add_metrics(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    E, C, G = d.emitted, d.correct, d.gold_has_match
    d["m_correct_write"] = E & C
    d["m_wrong_write"] = E & ~C
    d["m_wrong_write_nonmatch"] = E & ~G
    d["m_missing_required"] = G & ~E
    d["m_correct_withheld"] = ~G & ~E
    d["m_abstain"] = d.outcome.eq("ABSTAIN")
    d["m_reject"] = d.outcome.eq("REJECT")
    d["m_nomatch"] = d.outcome.eq("NO_MATCH")
    d["m_decision_cov"] = d.committed
    d["m_value_cov"] = E
    d["m_correct"] = C
    d["m_expected"] = G
    # cells: n rows per pair (instance count), fixed denominators
    n = d.groupby("pair_id").cells_expected.transform("max")
    d["c_rows"] = n
    d["c_correct"] = np.where(G & E, d.cells_emitted - d.cells_wrong, 0)
    d["c_wrong"] = d.cells_wrong
    d["c_wrong_nonmatch"] = np.where(~G, d.cells_wrong, 0)
    d["c_expected"] = d.cells_expected
    d["c_missing"] = d.cells_missing
    d["c_withheld_ok"] = np.where(~G & ~E, n, 0)
    return d


DEC_METRICS = ["m_decision_cov", "m_value_cov", "m_correct_write", "m_wrong_write", "m_wrong_write_nonmatch",
               "m_missing_required", "m_correct_withheld", "m_abstain", "m_reject", "m_nomatch", "m_correct", "m_expected"]


def cluster_boot(d: pd.DataFrame, num_fn, den_fn, cluster="pair_id", rng=None):
    g = d.groupby(cluster)
    num, den = num_fn(d).groupby(d[cluster]).sum().values.astype(float), den_fn(d).groupby(d[cluster]).sum().values.astype(float)
    est = num.sum() / den.sum() if den.sum() else np.nan
    if len(num) < 2:
        return est, np.nan, np.nan
    idx = rng.integers(0, len(num), size=(B, len(num)))
    bs = num[idx].sum(1) / np.maximum(den[idx].sum(1), 1e-12)
    return est, float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def paired_boot(d1, d2, num_fn, den_fn, cluster, rng):
    a = num_fn(d1).groupby(d1[cluster]).sum(); b = num_fn(d2).groupby(d2[cluster]).sum().reindex(a.index).fillna(0)
    den = den_fn(d1).groupby(d1[cluster]).sum().reindex(a.index)
    a, b, den = a.values.astype(float), b.values.astype(float), den.values.astype(float)
    est = (a.sum() - b.sum()) / den.sum()
    idx = rng.integers(0, len(a), size=(B, len(a)))
    bs = (a[idx].sum(1) - b[idx].sum(1)) / den[idx].sum(1)
    return est, float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def scope(d, s):
    return {"B": d[d.pair_id.str.startswith("B")], "C": d[d.pair_id.str.startswith("C")],
            "BC": d[d.pair_id.str[0].isin(["B", "C"])], "A": d[d.pair_id.str.startswith("A")]}[s]


def coverage_table(d, methods, rng):
    rows = []
    for s in ["B", "C", "BC"]:
        x = scope(d, s)
        for m in methods:
            y = x[x.method == m]
            if y.empty:
                continue
            r = {"scope": s, "method": m, "N": len(y), "expected_values": int(y.m_expected.sum())}
            for met in DEC_METRICS:
                est, lo, hi = cluster_boot(y, lambda z, met=met: z[met], lambda z: pd.Series(1, index=z.index), rng=rng)
                r[met], r[met + "_lo"], r[met + "_hi"] = est, lo, hi
            # completeness among expected values (fixed denominator = decisions that require a value)
            yy = y[y.m_expected]
            r["completeness_values"] = (yy.m_correct_write.sum() / len(yy)) if len(yy) else np.nan
            r["written_share_of_expected"] = (yy.m_value_cov.sum() / len(yy)) if len(yy) else np.nan
            # cells
            r["cells_expected"] = y.c_expected.sum()
            r["cells_correct_per_expected"] = y.c_correct.sum() / y.c_expected.sum()
            r["cells_wrong_per_expected"] = y.c_wrong.sum() / y.c_expected.sum()
            r["cells_missing_per_expected"] = y.c_missing.sum() / y.c_expected.sum()
            r["cells_wrong_nonmatch"] = y.c_wrong_nonmatch.sum()
            r["cells_wrong_per_emitted"] = y.c_wrong.sum() / max(y.cells_emitted.sum(), 1)
            est, lo, hi = cluster_boot(y, lambda z: z.c_correct, lambda z: z.c_expected, rng=rng)
            r["cells_completeness"], r["cells_completeness_lo"], r["cells_completeness_hi"] = est, lo, hi
            rows.append(r)
    return pd.DataFrame(rows)


def cost_table(d, methods, ratios, rng, base="llm"):
    rows = []
    for s in ["B", "C", "BC"]:
        x = scope(d, s)
        y0 = x[x.method == base].set_index(K).sort_index()
        for m in methods:
            y = x[x.method == m].set_index(K).sort_index()
            if y.empty:
                continue
            w, mi = y.m_wrong_write.mean(), y.m_missing_required.mean()
            w0, m0 = y0.m_wrong_write.mean(), y0.m_missing_required.mean()
            be = (mi - m0) / (w0 - w) if (w0 - w) > 0 else np.nan
            for r_ in ratios:
                c = r_ * y.m_wrong_write + y.m_missing_required
                c0 = r_ * y0.m_wrong_write + y0.m_missing_required
                yr, y0r = y.reset_index(), y0.reset_index()
                yr["cost"], y0r["cost"] = c.values, c0.values
                est, lo, hi = paired_boot(yr, y0r, lambda z: z.cost, lambda z: pd.Series(1, index=z.index), "pair_id", rng)
                rows.append({"scope": s, "base": base, "method": m, "ratio_wrong_to_missing": r_, "cost_per_decision": c.mean(),
                             "cost_base": c0.mean(), "diff_vs_base": est, "diff_lo": lo, "diff_hi": hi,
                             "break_even_ratio": be})
    return pd.DataFrame(rows)


def ladder_table(d, rng):
    rows = []
    for s in ["B", "C", "BC"]:
        x = scope(d, s)
        for m, lab, role in LADDER:
            y = x[x.method == m]
            r = {"scope": s, "method": m, "label": lab, "role": role}
            for met, f in [("silent", lambda z: z.m_wrong_write), ("accuracy", lambda z: z.m_correct),
                           ("value_cov", lambda z: z.m_value_cov), ("decision_cov", lambda z: z.m_decision_cov),
                           ("missing_required", lambda z: z.m_missing_required)]:
                est, lo, hi = cluster_boot(y, f, lambda z: pd.Series(1, index=z.index), rng=rng)
                r[met], r[met + "_lo"], r[met + "_hi"] = est, lo, hi
            rows.append(r)
    return pd.DataFrame(rows)


def increments(d, rng):
    """Paired differences isolating components (BC, B and C)."""
    steps = [("B5 -> full two-valued (unknown=pass, no repair): extra constraints", "llm+tv_pass_norepair", "llm+b5"),
             ("full two-valued: + repair", "llm+tv_pass", "llm+tv_pass_norepair"),
             ("full two-valued -> VISTA: three-valued + obligations", "llm+vista", "llm+tv_pass"),
             ("no-repair: two-valued -> three-valued+obligations", "llm+vista_norepair", "llm+tv_pass_norepair"),
             ("three-valued without obligations -> with obligations", "llm+vista", "llm+vista_noobligations"),
             ("unknown=fail -> VISTA", "llm+vista", "llm+tv_fail"),
             ("LLM -> VISTA (total)", "llm+vista", "llm")]
    rows = []
    for s in ["B", "C", "BC"]:
        x = scope(d, s)
        for lab, m1, m0 in steps:
            a = x[x.method == m1].sort_values(K).reset_index(drop=True)
            b = x[x.method == m0].sort_values(K).reset_index(drop=True)
            assert (a[K].values == b[K].values).all()
            r = {"scope": s, "step": lab, "to": m1, "from": m0}
            for met, f in [("silent", lambda z: z.m_wrong_write), ("accuracy", lambda z: z.m_correct),
                           ("value_cov", lambda z: z.m_value_cov), ("missing_required", lambda z: z.m_missing_required)]:
                est, lo, hi = paired_boot(a, b, f, lambda z: pd.Series(1, index=z.index), "pair_id", rng)
                r[met], r[met + "_lo"], r[met + "_hi"] = est, lo, hi
            rows.append(r)
    return pd.DataFrame(rows)


def industrial(d, rng, idx_path):
    x = scope(d, "B")
    idx = pd.read_csv(idx_path)
    idx = idx[idx.split == "test"].set_index(["pair_id", "target"])
    x = x.join(idx[["ai_evidence_status", "focus_flags"]], on=["pair_id", "target"])
    x["focus_flags"] = x.focus_flags.fillna("")
    meths = ["llm", "llm_verify", "llm+b5", "llm+tv_pass", "llm+vista"]
    out = []
    dec_cluster = x.pair_id + "|" + x.target
    x = x.assign(dcl=dec_cluster)

    def summ(sub, group, gval):
        for m in meths:
            y = sub[sub.method == m]
            if y.empty:
                continue
            # CIs resample whole schema pairs (= industrial families) when the subset spans >= 2 of them; within one
            # family only decisions can be resampled, which ignores family-level dependence (CI then too narrow)
            ccol = "pair_id" if y.pair_id.nunique() >= 2 else "dcl"
            r = {"group": group, "value": gval, "method": m, "decisions": y[["pair_id", "target"]].drop_duplicates().shape[0], "N": len(y),
                 "ci_cluster": "family" if ccol == "pair_id" else "decision (single family)"}
            for met, f in [("silent", lambda z: z.m_wrong_write), ("accuracy", lambda z: z.m_correct), ("value_cov", lambda z: z.m_value_cov),
                           ("missing_required", lambda z: z.m_missing_required)]:
                est, lo, hi = cluster_boot(y, f, lambda z: pd.Series(1, index=z.index), cluster=ccol, rng=rng)
                r[met], r[met + "_lo"], r[met + "_hi"] = est, lo, hi
            out.append(r)
    summ(x, "all", "all")
    for fam, sub in x.groupby("pair_id"):
        summ(sub, "family", fam)
    for mod, sub in x.groupby("model"):
        summ(sub, "model", mod)
    for st, sub in x.groupby("ai_evidence_status"):
        summ(sub, "evidence_status", st)
    summ(x[x.ai_evidence_status.eq("documented")], "reference", "documented only")
    summ(x[x.ai_evidence_status.isin(["documented", "inferred"])], "reference", "documented + inferred")
    summ(x[x.focus_flags.eq("")], "exclusion", "no focus flag")
    for flag in ["ambiguous unit / documentation", "pressure reference (gauge/absolute)", "inferred transformation/semantics",
                 "corrected vs physical speed", "identifier semantics", "array reduction"]:
        summ(x[~x.focus_flags.str.contains(flag, regex=False)], "exclusion", f"without: {flag}")
    for fam in sorted(x.pair_id.unique()):
        summ(x[x.pair_id != fam], "leave-one-family-out", f"without {fam}")
    return pd.DataFrame(out)


def unit_sensitivity(dp, dr, rng):
    rows = []
    for tag, d in [("pint (frozen)", dp), ("rotational frequency (post-hoc)", dr)]:
        for s in ["B", "C", "BC"]:
            x = scope(d, s)
            for m in ["llm", "llm+vista", "llm+vista_angleabstain", "llm+tv_pass"]:
                y = x[x.method == m]
                rows.append({"unit_semantics": tag, "scope": s, "method": m, "silent": y.m_wrong_write.mean(),
                             "accuracy": y.m_correct.mean(), "value_cov": y.m_value_cov.mean(),
                             "repairs": int(y.repair.eq("conversion").sum()),
                             "repairs_wrong": int((y.repair.eq("conversion") & ~y.correct).sum()),
                             "repairs_correct": int((y.repair.eq("conversion") & y.correct).sum())})
    return pd.DataFrame(rows)


def order_dependence(d):
    a = d[d.method == "llm+vista"].set_index(K).sort_index()
    rows = []
    for m in ["llm+vista_reversed", "llm+vista_orderind", "llm+vista_orderind_reversed"]:
        b = d[d.method == m].set_index(K).reindex(a.index)
        diff = (a[["outcome", "final_source"]].fillna("NA").astype(str) != b[["outcome", "final_source"]].fillna("NA").astype(str)).any(axis=1)
        ref = a if m != "llm+vista_orderind_reversed" else d[d.method == "llm+vista_orderind"].set_index(K).reindex(a.index)
        diff2 = (ref[["outcome", "final_source"]].fillna("NA").astype(str) != b[["outcome", "final_source"]].fillna("NA").astype(str)).any(axis=1)
        sc = scope(d, "BC")
        bc = sc[sc.method == m]
        rows.append({"variant": m, "compared_with": "llm+vista" if m != "llm+vista_orderind_reversed" else "llm+vista_orderind",
                     "decisions_differ_all": int(diff2.sum()), "decisions_total": len(a),
                     "decisions_differ_BC": int(diff2[[p[0] in "BC" for p in diff2.index.get_level_values(0)]].sum()),
                     "silent_BC": bc.m_wrong_write.mean(), "accuracy_BC": bc.m_correct.mean()})
    return pd.DataFrame(rows)


def fix_sensitivity(files: dict, rng):
    """T2 corrections compared with the frozen configuration (same cached LLM outputs)."""
    rows = []
    for tag, f in files.items():
        if not Path(f).exists():
            continue
        d = add_metrics(load(f))
        for s in ["B", "C", "BC"]:
            x = scope(d, s)
            for m in ["llm+vista", "llm+tv_pass", "llm+vista_orderind"]:
                y = x[x.method == m]
                l = x[x.method == "llm"].set_index(K).correct
                rj = y[y.outcome == "REJECT"].set_index(K)
                est, lo, hi = cluster_boot(y, lambda z: z.m_wrong_write, lambda z: pd.Series(1, index=z.index), rng=rng)
                rows.append({"config": tag, "scope": s, "method": m, "silent": est, "silent_lo": lo, "silent_hi": hi,
                             "accuracy": y.m_correct.mean(), "value_cov": y.m_value_cov.mean(),
                             "completeness": y[y.m_expected].m_correct_write.mean(),
                             "rejects_of_correct_llm": int(l.reindex(rj.index).sum())})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--posthoc", default=str(ROOT / "experiments/processed_outputs/posthoc_pint.csv"))
    ap.add_argument("--rotfreq", default=str(ROOT / "experiments/processed_outputs/posthoc_rotfreq.csv"))
    ap.add_argument("--decisions", default=None, help="unused; kept for interface symmetry")
    ap.add_argument("--out", default=str(ROOT / "results/posthoc"))
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    dp = add_metrics(load(a.posthoc))
    dr = add_metrics(load(a.rotfreq)) if Path(a.rotfreq).exists() else None
    methods = [m for m, _, _ in LADDER] + ["llm_verify+vista", "llm+vista_gate", "llm+vista_angleabstain", "llm+vista_orderind"]
    cov = coverage_table(dp, methods, rng); cov.to_csv(out / "coverage_completeness.csv", index=False)
    ratios = [0.5, 1, 2, 3, 5, 10]
    cost = pd.concat([cost_table(dp, [m for m, _, _ in LADDER], ratios, rng, base="llm"),
                      cost_table(dp, ["llm+vista", "llm+vista_norepair"], ratios, rng, base="llm+tv_pass")])
    cost.to_csv(out / "cost_sensitive.csv", index=False)
    lad = ladder_table(dp, rng); lad.to_csv(out / "baseline_ladder.csv", index=False)
    inc = increments(dp, rng); inc.to_csv(out / "increments.csv", index=False)
    ind = industrial(dp, rng, ROOT / "audits/dataset_b_review_index.csv"); ind.to_csv(out / "industrial_robustness.csv", index=False)
    od = order_dependence(dp); od.to_csv(out / "order_dependence.csv", index=False)
    if dr is not None:
        us = unit_sensitivity(dp, dr, rng); us.to_csv(out / "unit_sensitivity.csv", index=False)
    fx = fix_sensitivity({"frozen (T1)": a.posthoc,
                          "unit-parser fix": str(ROOT / "experiments/processed_outputs/posthoc_parserfix.csv"),
                          "rotational-frequency units": a.rotfreq,
                          "all fixes": str(ROOT / "experiments/processed_outputs/posthoc_allfix.csv")}, rng)
    fx.to_csv(out / "fix_sensitivity.csv", index=False)
    # per-model coverage (BC) for the figure
    pm = []
    for (s, m, mod), y in pd.concat([scope(dp, "B").assign(sc="B"), scope(dp, "C").assign(sc="C")]).groupby(["sc", "method", "model"]):
        if m in methods:
            pm.append({"scope": s, "method": m, "model": mod, "silent": y.m_wrong_write.mean(), "value_cov": y.m_value_cov.mean(),
                       "decision_cov": y.m_decision_cov.mean(), "correct_write": y.m_correct_write.mean(),
                       "completeness_values": y[y.m_expected].m_correct_write.mean(), "accuracy": y.m_correct.mean()})
    pd.DataFrame(pm).to_csv(out / "per_model_coverage.csv", index=False)
    print("written to", out)


if __name__ == "__main__":
    main()
