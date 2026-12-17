"""Cluster-aware statistics for the frozen protocol (see experiments/FROZEN_PROTOCOL.md).

- Point estimates: decision-level rates.
- 95% CI: cluster bootstrap over schema pairs (pairs resampled with replacement; all decisions and
  models of a resampled pair move together), percentile intervals, 10 000 resamples.
- Paired method comparison (same model, same decisions): difference of rates, cluster-bootstrap CI,
  and a two-sided sign-flip permutation test on pair-level differences; Holm correction across models.
- Effect size: risk difference and risk ratio of silent errors; Cohen's h for accuracy.
Outputs CSV files in results/statistics/.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import load, summarize  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/statistics"
B, SEED = int(__import__("os").environ.get("VISTA_BOOT", 10000)), 20261215
METRICS = {"silent_err_rate": lambda g: (g.emitted & ~g.correct).mean(), "accuracy": lambda g: g.correct.mean(),
           "coverage": lambda g: g.committed.mean()}


def _pair_stats(d: pd.DataFrame, metric: str) -> pd.DataFrame:
    """per-pair numerator/denominator for a rate metric"""
    if metric == "silent_err_rate":
        num = (d.emitted & ~d.correct)
    elif metric == "accuracy":
        num = d.correct
    elif metric == "coverage":
        num = d.committed
    elif metric == "selective_risk":
        x = d[d.emitted]  # conventional selective risk: wrong among written values (D15; pre-registered: / committed)
        return pd.DataFrame({"num": (~x.correct).groupby(x.pair_id).sum(), "den": x.groupby("pair_id").size()}).reindex(d.pair_id.unique()).fillna(0)
    return pd.DataFrame({"num": num.groupby(d.pair_id).sum(), "den": d.groupby("pair_id").size()})


def boot_ci(d: pd.DataFrame, metric: str, rng) -> tuple[float, float, float]:
    ps = _pair_stats(d, metric)
    num, den = ps.num.values, ps.den.values
    est = num.sum() / den.sum() if den.sum() else np.nan
    idx = rng.integers(0, len(ps), size=(B, len(ps)))
    bs = num[idx].sum(1) / np.maximum(den[idx].sum(1), 1)
    return est, float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def paired_diff(d1: pd.DataFrame, d2: pd.DataFrame, metric: str, rng) -> dict:
    """d1, d2: same decisions (aligned by pair_id,target). Returns diff = rate(d1) - rate(d2)."""
    p1, p2 = _pair_stats(d1, metric), _pair_stats(d2, metric)
    p = p1.join(p2, lsuffix="_1", rsuffix="_2").fillna(0)
    n1, n2, den = p.num_1.values, p.num_2.values, p.den_1.values
    est = (n1.sum() - n2.sum()) / den.sum()
    idx = rng.integers(0, len(p), size=(B, len(p)))
    bs = (n1[idx].sum(1) - n2[idx].sum(1)) / np.maximum(den[idx].sum(1), 1)
    # sign-flip permutation on pair-level differences (weighted by pair size)
    dif = n1 - n2
    obs = abs(dif.sum())
    signs = rng.choice([-1, 1], size=(B, len(dif)))
    perm = np.abs((signs * dif).sum(1))
    pval = (1 + (perm >= obs - 1e-12).sum()) / (B + 1)
    r1, r2 = n1.sum() / den.sum(), n2.sum() / den.sum()
    h = 2 * np.arcsin(np.sqrt(r1)) - 2 * np.arcsin(np.sqrt(r2))
    return {"est_1": r1, "est_2": r2, "diff": est, "ci_lo": float(np.percentile(bs, 2.5)), "ci_hi": float(np.percentile(bs, 97.5)),
            "p_perm": pval, "risk_ratio": (r1 / r2) if r2 > 0 else np.nan, "cohens_h": h, "n_pairs": len(p), "n_decisions": int(den.sum())}


def holm(pvals: pd.Series) -> pd.Series:
    order = pvals.sort_values().index
    m = len(pvals); adj = {}; prev = 0.0
    for i, k in enumerate(order):
        prev = max(prev, min(1.0, (m - i) * pvals[k])); adj[k] = prev
    return pd.Series(adj)[pvals.index]


def main(path: str):
    OUT.mkdir(parents=True, exist_ok=True)
    df = load(path)
    df = df[~df.method.str.contains("#r")]
    rng = np.random.default_rng(SEED)
    scopes = {"A": df[df.dataset == "A"], "B": df[df.dataset == "B"], "C": df[df.dataset == "C"], "BC": df[df.dataset.isin(["B", "C"])]}
    # 1. per method x model CIs
    rows = []
    for sc, d in scopes.items():
        for (meth, model), g in d.groupby(["method", "model"]):
            for met in ["silent_err_rate", "accuracy", "coverage", "selective_risk"]:
                e, lo, hi = boot_ci(g, met, rng)
                rows.append({"scope": sc, "method": meth, "model": model, "metric": met, "est": e, "ci_lo": lo, "ci_hi": hi,
                             "N": len(g), "n_pairs": g.pair_id.nunique()})
    pd.DataFrame(rows).to_csv(OUT / "method_metric_ci.csv", index=False)
    # 2. paired comparisons
    comps = [("llm+vista", "llm"), ("llm+vista", "llm_verify"), ("llm+vista", "llm+b5"), ("llm+vista", "llm+vista_closedworld"),
             ("llm+vista", "llm+vista_norepair"), ("llm_verify", "llm")]
    rows = []
    for sc, d in scopes.items():
        for m1, m2 in comps:
            for model in sorted(d[d.method == m1].model.unique()):
                a = d[(d.method == m1) & (d.model == model)].sort_values(["pair_id", "target"])
                b = d[(d.method == m2) & (d.model == model)].sort_values(["pair_id", "target"])
                if len(a) == 0 or len(a) != len(b):
                    continue
                for met in ["silent_err_rate", "accuracy", "coverage"]:
                    rows.append({"scope": sc, "comparison": f"{m1} vs {m2}", "model": model, "metric": met, **paired_diff(a, b, met, rng)})
    pc = pd.DataFrame(rows)
    pc["p_holm"] = np.nan
    for key, g in pc.groupby(["scope", "comparison", "metric"]):
        pc.loc[g.index, "p_holm"] = holm(g.p_perm).values
    pc.to_csv(OUT / "paired_comparisons.csv", index=False)
    # 3. pooled-over-models comparison (cluster = pair; all models move together)
    rows = []
    for sc, d in scopes.items():
        for m1, m2 in comps:
            a = d[d.method == m1].sort_values(["pair_id", "model", "target"]); b = d[d.method == m2].sort_values(["pair_id", "model", "target"])
            if len(a) and len(a) == len(b):
                for met in ["silent_err_rate", "accuracy", "coverage"]:
                    rows.append({"scope": sc, "comparison": f"{m1} vs {m2}", "model": "ALL", "metric": met, **paired_diff(a, b, met, rng)})
    pd.DataFrame(rows).to_csv(OUT / "pooled_comparisons.csv", index=False)
    # 4. plain summaries
    for sc, d in scopes.items():
        summarize(d).to_csv(OUT / f"summary_{sc}.csv", index=False)
    print("wrote", OUT)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "experiments/processed_outputs/test_decisions.csv"))
