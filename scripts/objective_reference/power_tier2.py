"""Power of the pre-registered tests if Amendment 2 is adopted (Tier 2 items of Dataset I only).
Same simulation model and calibration as analysis/power_amendment.py (exploratory dataset C differences), with the
actual Tier 2 cluster sizes (x 3 models) instead of a uniform 48 decision rows per cluster. Planning aid, not a result.
usage: .venv/bin/python -I scripts/objective_reference/power_tier2.py"""
import itertools, json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "analysis")); import confirmatory_v2 as C   # holm() only
rng = np.random.default_rng(20261215)
s = json.loads((ROOT / "results/objective_reference/summary.json").read_text())
cl = {p: v for p, v in s["clusters_raw"].items() if p.startswith("I_")}
sizes = {}
for p, v in s["I"]["per_pair"].items():
    sizes[cl.get(p, p)] = sizes.get(cl.get(p, p), 0) + v["tier2"]
cal = pd.read_csv(ROOT / "results/power_amendment/calibration_exploratory.csv").set_index(["comparison", "dataset"])
def sim(ns, mu, tau, sims):
    ns = np.asarray(ns, float); d = np.clip(rng.normal(mu, tau, size=(sims, len(ns))), -0.5, 0.5)
    return np.round(ns * d + rng.normal(0, np.sqrt(np.maximum(ns * np.abs(d) * (1 - np.abs(d)), 0.5))))
def pmat(D):
    sg = np.array(list(itertools.product([-1, 1], repeat=D.shape[1])), float)
    return (np.abs(D @ sg.T) >= np.abs(D.sum(1))[:, None] - 1e-12).mean(1)
nI = [3 * v for v in sizes.values()]; nS = [3 * 130 / 12] * 12
rows = []
for eff in (1.0, 0.5, 0.25):
    for het in (0.5, 1.0, 2.0):
        P, NEG = [], []
        for sc, ns in (("I", nI), ("S", nS)):
            for comp in ("vista_v2-direct", "vista_v2-b8"):
                mu, tau = cal.loc[(comp, "C"), "mean"] * eff, cal.loc[(comp, "C"), "sd"] * het
                D = sim(ns, mu, tau, 2000); P.append(pmat(D)); NEG.append(D.sum(1) < 0)
        P = np.stack(P, 1); NEG = np.stack(NEG, 1)
        sup = (np.array([C.holm(list(r)) for r in P]) < 0.05) & NEG
        for j, (sc, comp) in enumerate([("I", "direct"), ("I", "b8"), ("S", "direct"), ("S", "b8")]):
            rows.append({"effect_scale": eff, "heterogeneity_scale": het, "scope": sc, "comparison": f"vista_v2-{comp}", "holm_power": round(float(sup[:, j].mean()), 3)})
out = ROOT / "results/objective_reference"; df = pd.DataFrame(rows); df.to_csv(out / "power_tier2.csv", index=False)
print("Tier 2 decisions per cluster:", sizes, "total", sum(sizes.values()), "K_I", len(sizes))
print(df.pivot_table(index=["scope", "comparison", "effect_scale"], columns="heterogeneity_scale", values="holm_power").to_string())
