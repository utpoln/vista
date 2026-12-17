"""Frozen analysis for the final validation (FROZEN_V2_PROTOCOL.md). One script for both uses:
  * exploratory: existing held-out data (B, C), which shaped v2, so the label is EXPLORATORY;
  * confirmatory: fresh data (I = industrial, S = synthetic), analysed once, after the protocol freeze.

usage:
  python analysis/confirmatory_v2.py --v1 <decisions v1 (--posthoc)> --v2 <decisions v2 (--v2)> \
      --scopes I,S --proposer llm --label confirmatory --out results/v2/confirmatory

Methods compared (proposals reused across all validators):
  direct proposer | B8- two-valued, no repair (v2) | B8 two-valued (v2) | VISTA v1 | VISTA v2 [| VISTA v2 dimensional]
Primary scoring:
  * decisions from a missing or unparseable mapping response are incorrect (decomposition.rescore_no_output);
  * items adjudicated INDETERMINATE are excluded. Including them is a reported sensitivity analysis.
Uncertainty: cluster bootstrap over schema pairs (B = VISTA_BOOT, default 10000; seed 20261215), percentile intervals.
Paired tests: two-sided sign-flip permutation test over clusters (exact if <= 16 clusters, else 20000 draws).
Clusters (amendment 1, AMENDED_CONFIRMATORY_PROTOCOL.md): schema pairs by default; with --clusters FILE, pairs that are
not independent (same provider, site and export system) are merged into one cluster before any statistic is computed.
Equal-cluster-weight p-values are written as a sensitivity analysis next to the primary (decision-weighted) ones.
Primary hypotheses (confirmatory label only), Holm-adjusted over the family listed in PRIMARY:
  H1  silent error rate: VISTA v2 < direct LLM         (industrial I, synthetic S)
  H2  silent error rate: VISTA v2 < B8 two-valued (v2) (industrial I, synthetic S)
Reported with equal prominence, not tested for superiority: value completeness, missing required values, value-writing
coverage, accuracy, selective risk, cell outcomes, expected cost at c_w/c_m in RATIOS, and break-even ratios with CIs.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vista.evaluation.decomposition import decision_categories, cell_categories, rescore_no_output  # noqa: E402

SEED, B = 20261215, int(os.environ.get("VISTA_BOOT", "10000"))
RATIOS = [0.5, 1, 2, 3, 5, 10]
PRIMARY = [("H1", "vista_v2", "direct"), ("H2", "vista_v2", "b8")]


def method_map(proposer: str) -> dict:
    p = proposer
    return {"direct": ("v1", p), "b8minus": ("v2", f"{p}+tv_pass_norepair_v2"), "b8": ("v2", f"{p}+tv_pass_v2"),
            "vista_v1": ("v1", f"{p}+vista"), "vista_v2": ("v2", f"{p}+vista_v2"),
            "vista_v2_dimensional": ("v2", f"{p}+vista_v2_dimensional")}


LABELS = {"direct": "Direct proposer", "b8minus": "B8- two-valued, no repair (v2)", "b8": "B8 two-valued with repair (v2)",
          "vista_v1": "VISTA v1", "vista_v2": "VISTA v2", "vista_v2_dimensional": "VISTA v2, dimensional obligations (ext.)"}


def load(path: Path, rescore: bool) -> pd.DataFrame:
    d = pd.read_csv(path, low_memory=False)
    d = d[~d.method.str.contains("#r")].copy()
    fp = Path(str(path).replace(".csv", "_failures.csv"))
    if rescore and fp.exists() and fp.stat().st_size > 1:
        d["correct"] = rescore_no_output(d, pd.read_csv(fp))
    for c in ["emitted", "correct", "gold_has_match", "committed"]:
        d[c] = d[c].astype(str).str.lower().eq("true")
    d["indeterminate"] = d.get("indeterminate", pd.Series(False, index=d.index)).astype(str).str.lower().eq("true")
    return d


def per_row(d: pd.DataFrame) -> pd.DataFrame:
    dc, cc = decision_categories(d), cell_categories(d)
    x = pd.concat([d[["pair_id", "model", "target", "dataset"]], dc, cc], axis=1)
    x["wrong"] = dc.wrong_required | dc.spurious_write
    x["written"] = d.emitted
    x["required"] = d.gold_has_match
    x["correct"] = d.correct
    return x


def ratio_stats(x: pd.DataFrame) -> dict:
    """Sums per cluster -> ratios; robust to empty denominators."""
    s = x.sum(numeric_only=True)
    n = len(x)
    f = lambda a, b: float(a / b) if b else np.nan
    return {"silent": f(s.wrong, n), "value_cov": f(s.written, n), "accuracy": f(s.correct, n),
            "sel_risk": f(s.wrong, s.written), "completeness": f(s.correct_write, s.required),
            "missing": f(s.missing_required, n), "spurious": f(s.spurious_write, n),
            "cell_correct_per_expected": f(s.cell_correct, s.cell_expected),
            "cell_wrong_per_expected": f(s.cell_wrong_required, s.cell_expected),
            "cell_missing_per_expected": f(s.cell_missing, s.cell_expected),
            "cell_spurious_per_expected": f(s.cell_spurious, s.cell_expected)}


def fast_cluster_sums(x: pd.DataFrame, cols: list) -> pd.DataFrame:
    g = x.groupby("pair_id")[cols].sum()
    g["n"] = x.groupby("pair_id").size()
    return g


class Boot:
    """Vectorised cluster bootstrap: one B x K resampling matrix per scope, shared by all methods (paired)."""
    def __init__(self, sums: dict, rng):
        k = len(next(iter(sums.values())))
        self.idx = rng.integers(0, k, size=(B, k))
        self.z = {m: {c: s[c].values.astype(float)[self.idx].sum(axis=1) for c in s.columns} for m, s in sums.items()}

    def __getitem__(self, m):
        return self.z[m]


def q(v, lo=True):
    v = np.asarray(v, dtype=float); v = v[~np.isnan(v)]
    if not len(v):
        return np.nan
    return float(np.quantile(v, 0.025 if lo else 0.975, method="lower" if lo else "higher"))


def div(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(b > 0, a / np.where(b > 0, b, 1), np.nan)


def break_even_vec(wa, ma, wb, mb):
    """r* = (m_a - m_b)/(w_b - w_a); 0 if A is never worse, inf if A is never cheaper."""
    dw, dm = wb - wa, ma - mb
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where((dw > 0) & (dm > 0), dm / np.where(dw != 0, dw, 1), np.nan)
    r = np.where((dw >= 0) & (dm <= 0), 0.0, r)
    r = np.where((dw <= 0) & (dm >= 0) & ~((dw == 0) & (dm == 0)), np.inf, r)
    r = np.where((dw < 0) & (dm < 0), dm / np.where(dw != 0, dw, 1), r)  # A more wrong, fewer missing: A cheaper BELOW r
    return r


def perm_p(diff_by_cluster: np.ndarray, rng) -> float:
    k = len(diff_by_cluster)
    obs = abs(diff_by_cluster.sum())
    if k <= 16:
        signs = np.array(list(itertools.product([-1, 1], repeat=k)))
    else:
        signs = rng.choice([-1, 1], size=(20000, k))
    stats = np.abs((signs * diff_by_cluster).sum(axis=1))
    return float((stats >= obs - 1e-12).mean())


def holm(ps: list) -> list:
    o = np.argsort(ps); m = len(ps); adj = [0.0] * m; run = 0.0
    for r, i in enumerate(o):
        run = max(run, (m - r) * ps[i]); adj[i] = min(1.0, run)
    return adj


COLS = ["wrong", "written", "correct", "correct_write", "required", "missing_required", "spurious_write",
        "cell_correct", "cell_expected", "cell_wrong_required", "cell_missing", "cell_spurious"]


def analyse(frames: dict, scopes: list, label: str, out: Path, include_indeterminate: bool):
    rng = np.random.default_rng(SEED)
    rows, comp, costs, be, tests = [], [], [], [], []
    for sc in scopes:
        R = {}
        for key, d in frames.items():
            x = d[d.dataset.isin(sc.split("+"))]
            if not include_indeterminate:
                x = x[~x.indeterminate]
            if len(x):
                R[key] = per_row(x).sort_values(["pair_id", "model", "target"]).reset_index(drop=True)
        if "direct" not in R:
            continue
        keys = list(R)
        # point estimates + cluster bootstrap CIs
        sums = {k: fast_cluster_sums(R[k], COLS) for k in keys}
        pairs = sums["direct"].index
        sums = {k: s_.reindex(pairs).fillna(0) for k, s_ in sums.items()}
        K = len(pairs)
        Z = Boot(sums, rng)
        for k in keys:
            st = ratio_stats(R[k]); z = Z[k]
            r = {"scope": sc, "method": LABELS[k], "key": k, "decisions": len(R[k]), "pairs": K, **st}
            for met, v in [("silent", div(z["wrong"], z["n"])), ("completeness", div(z["correct_write"], z["required"])),
                           ("sel_risk", div(z["wrong"], z["written"])), ("value_cov", div(z["written"], z["n"])),
                           ("missing", div(z["missing_required"], z["n"])), ("accuracy", div(z["correct"], z["n"]))]:
                r[f"{met}_lo"], r[f"{met}_hi"] = q(v), q(v, False)
            rows.append(r)
        # paired comparisons, costs and break-even ratios
        for a_, b_ in [("vista_v2", "direct"), ("vista_v2", "b8"), ("vista_v2", "vista_v1"), ("b8", "direct"),
                       ("b8", "b8minus"), ("vista_v2_dimensional", "vista_v2"), ("vista_v2_dimensional", "b8"), ("vista_v1", "b8")]:
            if a_ not in sums or b_ not in sums:
                continue
            A, Bm, za, zb = sums[a_], sums[b_], Z[a_], Z[b_]
            n = A.n.sum()
            for met, num in [("silent", "wrong"), ("missing", "missing_required"), ("accuracy", "correct"), ("value_cov", "written")]:
                est = (A[num].sum() - Bm[num].sum()) / n
                v = div(za[num] - zb[num], za["n"])
                p = perm_p((A[num] - Bm[num]).values.astype(float), rng)
                comp.append({"scope": sc, "a": LABELS[a_], "b": LABELS[b_], "key": f"{a_}-{b_}", "metric": met, "diff": est,
                             "lo": q(v), "hi": q(v, False), "p_perm": p, "pairs": K})
            est = A.correct_write.sum() / A.required.sum() - Bm.correct_write.sum() / Bm.required.sum() if A.required.sum() else np.nan
            v = div(za["correct_write"], za["required"]) - div(zb["correct_write"], zb["required"])
            comp.append({"scope": sc, "a": LABELS[a_], "b": LABELS[b_], "key": f"{a_}-{b_}", "metric": "completeness", "diff": est,
                         "lo": q(v), "hi": q(v, False), "p_perm": np.nan, "pairs": K})
            est = float(break_even_vec(A.wrong.sum() / n, A.missing_required.sum() / n, Bm.wrong.sum() / n, Bm.missing_required.sum() / n))
            v = break_even_vec(div(za["wrong"], za["n"]), div(za["missing_required"], za["n"]),
                               div(zb["wrong"], zb["n"]), div(zb["missing_required"], zb["n"]))
            be.append({"scope": sc, "a": LABELS[a_], "b": LABELS[b_], "key": f"{a_}-{b_}", "break_even": est,
                       "lo": q(v), "hi": q(v, False), "share_boot_never_cheaper": float(np.mean(np.isinf(v))),
                       "share_boot_never_worse": float(np.mean(v == 0)),
                       "note": "A (fewer wrong values) is cheaper for c_w/c_m above the ratio; inf: never; 0: always"})
            for r_ in RATIOS:
                ca = (r_ * A.wrong.sum() + A.missing_required.sum()) / n
                cb = (r_ * Bm.wrong.sum() + Bm.missing_required.sum()) / n
                v = div(r_ * (za["wrong"] - zb["wrong"]) + za["missing_required"] - zb["missing_required"], za["n"])
                costs.append({"scope": sc, "a": LABELS[a_], "b": LABELS[b_], "key": f"{a_}-{b_}", "c_w_over_c_m": r_,
                              "cost_a": ca, "cost_b": cb, "diff": ca - cb, "lo": q(v), "hi": q(v, False)})
        if label == "confirmatory":
            for h, a_, b_ in PRIMARY:
                c = [r for r in comp if r["scope"] == sc and r["key"] == f"{a_}-{b_}" and r["metric"] == "silent"]
                if c:
                    A, Bm = sums[a_], sums[b_]
                    pe = perm_p(((A.wrong - Bm.wrong) / A.n.where(A.n > 0, 1)).values.astype(float), rng)
                    tests.append({"hypothesis": h, "scope": sc, **c[0], "p_perm_equal_weight": pe})
    out.mkdir(parents=True, exist_ok=True)
    tag = "" if not include_indeterminate else "_incl_indeterminate"
    pd.DataFrame(rows).to_csv(out / f"summary{tag}.csv", index=False)
    pd.DataFrame(comp).to_csv(out / f"paired{tag}.csv", index=False)
    pd.DataFrame(costs).to_csv(out / f"costs{tag}.csv", index=False)
    pd.DataFrame(be).to_csv(out / f"break_even{tag}.csv", index=False)
    if tests:
        t = pd.DataFrame(tests); t["p_holm"] = holm(t.p_perm.tolist())
        t["p_holm_equal_weight"] = holm(t.p_perm_equal_weight.tolist())   # sensitivity only
        t["supported"] = (t.p_holm < 0.05) & (t["diff"] < 0)
        t.to_csv(out / f"primary_hypotheses{tag}.csv", index=False)
    (out / "LABEL.txt").write_text(label.upper() + "\n")
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--v1", required=True); ap.add_argument("--v2", required=True)
    ap.add_argument("--scopes", required=True, help="comma list; '+' pools datasets, e.g. B,C,B+C")
    ap.add_argument("--proposer", default="llm"); ap.add_argument("--label", choices=["exploratory", "confirmatory"], required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--no-rescore", action="store_true")
    ap.add_argument("--clusters", default=None, help="JSON {pair_id: cluster_id}; unlisted pairs are their own cluster")
    a = ap.parse_args()
    files = {"v1": load(Path(a.v1), not a.no_rescore), "v2": load(Path(a.v2), not a.no_rescore)}
    if a.clusters:
        cl = json.loads(Path(a.clusters).read_text())
        cl = {k: v for k, v in cl.items() if not k.startswith("_")}
        for f in files.values():
            f["pair_id"] = f.pair_id.map(lambda p: cl.get(p, p))
    frames = {}
    for k, (f, m) in method_map(a.proposer).items():
        d = files[f][files[f].method == m]
        if len(d):
            frames[k] = d
    scopes = a.scopes.split(",")
    s = analyse(frames, scopes, a.label, Path(a.out), include_indeterminate=False)
    if any(fr.indeterminate.any() for fr in frames.values()):
        analyse(frames, scopes, a.label, Path(a.out), include_indeterminate=True)
    print(s[["scope", "method", "decisions", "silent", "value_cov", "completeness", "sel_risk", "accuracy"]].round(3).to_string())


if __name__ == "__main__":
    main()
