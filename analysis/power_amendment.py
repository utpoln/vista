"""Statistical resolution and power for the confirmatory protocol amendment (A1). Uses NO fresh data.

1. Exact resolution of the frozen two-sided sign-flip test (analysis/confirmatory_v2.perm_p) and of Holm's step-down
   procedure over the four primary tests, verified by brute force (all 2^K sign vectors, all p-value orderings).
2. Effect of zero differences and ties.
3. Power by simulation: per-family differences in silent-error counts are drawn from a model calibrated on the
   EXPLORATORY per-pair differences (existing B/C decisions, v2 vs direct and v2 vs B8), with scaled effect sizes and
   heterogeneity. The frozen statistic (sum of per-pair count differences, models pooled) and the frozen Holm rule are
   applied exactly.
Writes results/power_amendment/*.csv. Deterministic (seed 20261215).
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "src"))
import confirmatory_v2 as C  # noqa: E402  (frozen functions: perm_p, holm, per_row, load, method_map)

OUT = ROOT / "results/power_amendment"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261215)


# ---------------------------------------------------------------- 1. exact resolution
def min_p(k: int) -> float:
    return C.perm_p(np.ones(k), rng)          # all pairs favour A: the most extreme attainable result


def holm_bruteforce(ps):
    """Holm step-down, written independently: reject in order while p_(i) <= alpha/(m-i+1); adjusted = running max."""
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj, run = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


rows = []
for kI in range(5, 13):
    pI = min_p(kI)
    best_I = []
    # best case for the I tests: every attainable combination of four p-values (two I, two S with K_S = 12)
    for pS1, pS2 in itertools.product([min_p(12), 0.01, 0.04, 0.2], repeat=2):
        a1 = holm_bruteforce([pI, pI, pS1, pS2]); a2 = C.holm([pI, pI, pS1, pS2])
        assert np.allclose(a1, a2), (a1, a2)
        best_I.append(max(a1[0], a1[1]))
    rows.append({"K_I": kI, "min_two_sided_p": pI, "min_p_exact": f"2/2^{kI}",
                 "best_holm_adjusted_p_for_both_I_tests": min(best_I),
                 "I_test_can_reach_0.05": min(best_I) < 0.05})
res = pd.DataFrame(rows)
# brute-force check of the exact p-value: enumerate all sign vectors independently of perm_p
for k in (6, 10):
    d = np.arange(1, k + 1, dtype=float)
    tot = sum(abs(sum(s * x for s, x in zip(sg, d))) >= abs(d.sum()) - 1e-12 for sg in itertools.product([-1, 1], repeat=k))
    assert abs(tot / 2 ** k - C.perm_p(d, rng)) < 1e-15
res.to_csv(OUT / "resolution.csv", index=False)

# ---------------------------------------------------------------- 2. zeros and ties
z = []
for k, nz in [(10, 0), (10, 2), (10, 4)]:
    d = np.r_[np.ones(k - nz), np.zeros(nz)]
    z.append({"K": k, "zero_differences": nz, "min_p_with_zeros": C.perm_p(d, rng), "equals_min_p_of_K_minus_zeros": min_p(k - nz)})
pd.DataFrame(z).to_csv(OUT / "zeros.csv", index=False)

# ---------------------------------------------------------------- 3. calibration on exploratory per-pair differences
v1 = C.load(ROOT / "experiments/processed_outputs/posthoc_pint.csv", True)
v2 = C.load(ROOT / "experiments/processed_outputs/v2_exploratory_BC.csv", True)
mm = C.method_map("llm")
frames = {}
for k, (src, meth) in mm.items():
    d = (v1 if src == "v1" else v2)
    d = d[d.method == meth]
    frames[k] = C.per_row(d).groupby("pair_id").agg(wrong=("wrong", "sum"), n=("wrong", "size"))
cal = []
for b in ("direct", "b8"):
    diff = (frames["vista_v2"].wrong - frames[b].wrong) / frames["vista_v2"].n      # per-pair difference in silent rate
    for ds in ("B", "C"):
        x = diff[diff.index.str.startswith(ds)]
        cal.append({"comparison": f"vista_v2-{b}", "dataset": ds, "pairs": len(x), "mean": x.mean(), "sd": x.std(ddof=1),
                    "share_negative": (x < 0).mean(), "share_zero": (x == 0).mean(), "share_positive": (x > 0).mean()})
cal = pd.DataFrame(cal)
cal.to_csv(OUT / "calibration_exploratory.csv", index=False)


def simulate(K, n_per_pair, mu, tau, sims=4000):
    """Per-pair true rate difference delta_k ~ N(mu, tau^2), truncated to [-0.5, 0.5]; observed count difference =
    round(n * delta_k + binomial-like noise). Returns array (sims, K) of count differences."""
    delta = np.clip(rng.normal(mu, tau, size=(sims, K)), -0.5, 0.5)
    noise_sd = np.sqrt(np.maximum(n_per_pair * np.abs(delta) * (1 - np.abs(delta)), 0.5))
    return np.round(n_per_pair * delta + rng.normal(0, noise_sd)).astype(float)


def exact_p_matrix(D):
    K = D.shape[1]
    signs = np.array(list(itertools.product([-1, 1], repeat=K)), dtype=float)
    obs = np.abs(D.sum(1))
    stats = np.abs(D @ signs.T)
    return (stats >= obs[:, None] - 1e-12).mean(1)


sc = []
n_I = 3 * 16          # ~160 decisions over 10 families x 3 models -> ~48 decision rows per pair
n_S = 3 * 130 / 12
base = cal.set_index(["comparison", "dataset"])
for comp in ("vista_v2-direct", "vista_v2-b8"):
    mu0 = base.loc[(comp, "C"), "mean"]; tau0 = base.loc[(comp, "C"), "sd"]
    for eff in (1.0, 0.5, 0.25, 0.0):
        for het in (0.5, 1.0, 2.0):
            for K in (6, 8, 10):
                DI = simulate(K, n_I, mu0 * eff, tau0 * het)
                pI = exact_p_matrix(DI)
                sc.append({"comparison": comp, "effect_scale": eff, "mu_rate_diff": mu0 * eff, "heterogeneity_scale": het,
                           "tau": tau0 * het, "K_I": K, "unadjusted_power": float(np.mean((pI < 0.05) & (DI.sum(1) < 0))),
                           "p_le_0.0125": float(np.mean((pI <= 0.0125) & (DI.sum(1) < 0))), "p_le_0.025": float(np.mean((pI <= 0.025) & (DI.sum(1) < 0)))})
pw = pd.DataFrame(sc)

# joint Holm power for the full family of 4 tests under the calibrated effects (K_S = 12)
joint = []
for eff in (1.0, 0.5, 0.25):
    for het in (0.5, 1.0, 2.0):
        for K in (6, 8, 10):
            p = {}
            for comp in ("vista_v2-direct", "vista_v2-b8"):
                mu0 = base.loc[(comp, "C"), "mean"]; tau0 = base.loc[(comp, "C"), "sd"]
                DI = simulate(K, n_I, mu0 * eff, tau0 * het, sims=2000)
                DS = simulate(12, n_S, mu0 * eff, tau0 * het, sims=2000)
                p[("I", comp)] = (exact_p_matrix(DI), DI.sum(1) < 0)
                p[("S", comp)] = (exact_p_matrix(DS), DS.sum(1) < 0)
            keys = list(p)
            P = np.stack([p[k][0] for k in keys], 1); NEG = np.stack([p[k][1] for k in keys], 1)
            adj = np.array([C.holm(list(r)) for r in P])
            sup = (adj < 0.05) & NEG
            for j, k in enumerate(keys):
                joint.append({"scope": k[0], "comparison": k[1], "effect_scale": eff, "heterogeneity_scale": het, "K_I": K,
                              "holm_power": float(sup[:, j].mean())})
pd.DataFrame(joint).to_csv(OUT / "holm_power.csv", index=False)
pw.to_csv(OUT / "power_unadjusted.csv", index=False)
print(res.to_string(index=False)); print(cal.round(3).to_string(index=False))
print(pd.DataFrame(joint).pivot_table(index=["comparison", "effect_scale", "heterogeneity_scale"], columns=["scope", "K_I"], values="holm_power").round(2).to_string())

# ---------------------------------------------------------------- 4. empirical scenario (resampling exploratory C pairs)
emp = []
for comp, b in (("vista_v2-direct", "direct"), ("vista_v2-b8", "b8")):
    dC = ((frames["vista_v2"].wrong - frames[b].wrong) / frames["vista_v2"].n)
    dC = dC[dC.index.str.startswith("C")].values
    for eff in (1.0, 0.5, 0.25):
        for K in (6, 8, 10):
            draws = rng.choice(dC, size=(4000, K)) * eff
            D = np.round(draws * n_I + rng.normal(0, np.sqrt(np.maximum(n_I * np.abs(draws) * (1 - np.abs(draws)), 0.5))))
            p = exact_p_matrix(D)
            emp.append({"comparison": comp, "effect_scale": eff, "K_I": K,
                        "power_unadjusted_0.05": float(np.mean((p < 0.05) & (D.sum(1) < 0))),
                        "power_at_holm_rank3_0.025": float(np.mean((p <= 0.025) & (D.sum(1) < 0))),
                        "power_at_holm_rank1_0.0125": float(np.mean((p <= 0.0125) & (D.sum(1) < 0))),
                        "mean_zero_clusters": float((D == 0).sum(1).mean())})
pd.DataFrame(emp).to_csv(OUT / "power_empirical.csv", index=False)
print(pd.DataFrame(emp).round(2).to_string(index=False))
