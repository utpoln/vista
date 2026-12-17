"""Recompute the four confirmatory hypothesis tests from the public cluster-level counts.

The frozen analysis (analysis/confirmatory_v2.py) computes, for each independent cluster k, the difference d_k between the
number of wrong values written by two methods (models pooled), and applies an exact two-sided sign-flip test to
T = |sum_k d_k|, followed by Holm's adjustment over the four tests. Those steps need only the per-cluster counts in
results/final/per_cluster.csv, which are public. This script reuses the frozen perm_p and holm functions unchanged.

Bootstrap confidence intervals are not recomputed here (they are reported in results/v2/confirmatory_IS/).

Usage:  python analysis/tests_from_cluster_counts.py [results/final/per_cluster.csv]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from confirmatory_v2 import holm, perm_p  # noqa: E402  (frozen implementation)

TESTS = [("H1", "I", "vista_v2", "direct"), ("H2", "I", "vista_v2", "b8"),
         ("H1", "S", "vista_v2", "direct"), ("H2", "S", "vista_v2", "b8")]


def main(path: str) -> None:
    pc = pd.read_csv(path)
    rows = []
    for hyp, scope, a, b in TESTS:
        d = pc[pc.scope == scope].pivot_table(index="cluster", columns="method", values=["wrong", "n"], aggfunc="sum")
        diff = (d["wrong"][a] - d["wrong"][b]).to_numpy(dtype=float)
        silent = lambda m: d["wrong"][m].sum() / d["n"][m].sum()  # noqa: E731
        rows.append(dict(test=f"{hyp}-{scope}", comparison=f"{a} vs {b}", clusters=len(diff),
                         nonzero_clusters=int((diff != 0).sum()), silent_a=round(silent(a), 3),
                         silent_b=round(silent(b), 3), delta=round(silent(a) - silent(b), 3),
                         p=perm_p(diff, np.random.default_rng(0))))
    out = pd.DataFrame(rows)
    out["p_holm"] = holm(out.p.tolist())
    out["supported"] = out.p_holm < 0.05
    print(out.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/final/per_cluster.csv")
