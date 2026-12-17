"""Per-method summary metrics with exact denominators.

Metrics (N = number of decisions):
  coverage        = committed / N                    (committed = not ABSTAIN)
  accuracy        = correct / N                       (abstentions count as not correct)
  selective_acc   = correct / committed
  silent_err_rate = emitted-but-wrong / N             (false acceptances; integrated value wrong/spurious)
  selective_risk  = emitted-but-wrong / emitted       (conventional: wrong values among values written; D15)
  silent_per_committed = emitted-but-wrong / committed (the pre-registered "selective risk"; kept for traceability)
  precision       = emitted&correct / emitted ; recall = emitted&correct / gold_has_match ; F1
  corr_*          = the same on correspondences only (transform ignored)
  dn_error_rate   = wrong integrated cells / emitted cells (Datasets B, C)
"""
from __future__ import annotations

import sys
import numpy as np
import pandas as pd


def summarize(df: pd.DataFrame, by=("method", "model")) -> pd.DataFrame:
    def f(g):
        N = len(g); com = g.committed.sum(); em = g.emitted.sum(); cor = g.correct.sum()
        em_ok = (g.emitted & g.correct).sum(); em_corr = (g.emitted & g.corr_ok).sum()
        gm = g.gold_has_match.sum(); silent = (g.emitted & ~g.correct).sum()
        P = em_ok / em if em else np.nan; R = em_ok / gm if gm else np.nan
        cP = em_corr / em if em else np.nan; cR = em_corr / gm if gm else np.nan
        out = {"N": N, "committed": com, "emitted": em, "correct": cor, "silent_errors": silent,
               "coverage": com / N, "accuracy": cor / N, "selective_acc": cor / com if com else np.nan,
               "silent_err_rate": silent / N, "selective_risk": silent / em if em else np.nan,
               "silent_per_committed": silent / com if com else np.nan,
               "precision": P, "recall": R, "F1": 2 * P * R / (P + R) if P and R and P + R else 0.0,
               "corr_precision": cP, "corr_recall": cR,
               "corr_F1": 2 * cP * cR / (cP + cR) if cP and cR and cP + cR else 0.0}
        if "cells_emitted" in g and g.cells_emitted.notna().any():
            ce = g.cells_emitted.sum(); cw = g.cells_wrong.sum()
            out.update(cells_emitted=ce, cells_wrong=cw, dn_error_rate=cw / ce if ce else np.nan,
                       cells_expected=g.cells_expected.sum(), cells_missing=g.cells_missing.sum())
        return pd.Series(out)
    return df.groupby(list(by), dropna=False).apply(f).reset_index()


def load(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    for c in ["committed", "emitted", "correct", "corr_ok", "gold_has_match", "silent_error"]:
        df[c] = df[c].astype(bool)
    return df


if __name__ == "__main__":
    df = load(sys.argv[1])
    sel = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    if sel:
        df = df[df.dataset.isin(sel)]
    s = summarize(df)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
    cols = ["method", "model", "N", "coverage", "accuracy", "selective_acc", "silent_err_rate", "selective_risk", "F1", "corr_F1", "dn_error_rate"]
    print(s[[c for c in cols if c in s]].round(3).to_string())
