"""Mutually exclusive outcome decompositions with fixed denominators (final validation round).

Decision level. Every decision falls in exactly one of five categories, so the shares sum to 1. The flags are:
E = a value is written; C = the decision is correct; G = the reference requires a value.

    correct_write      E &  C &  G
    wrong_required     E & ~C &  G    (wrong source or wrong transformation for a required target)
    spurious_write     E &       ~G   (a value written into a target the reference leaves empty; never correct)
    missing_required  ~E &       G    (abstained, rejected, no-match or no output)
    withheld_ok       ~E &      ~G    (nothing written where nothing is required)

    silent error rate   = (wrong_required + spurious_write) / decisions
    selective risk      = (wrong_required + spurious_write) / written values   (conventional definition)
    value completeness  = correct_write / required decisions

Cell level. The population is every target cell: one per decision per held-out instance row. Five exclusive
categories: correct, wrong_required, missing, spurious, empty_ok. Restricted to expected cells (required targets),
correct + wrong_required + missing = expected cells.

Inference failures. A response that is missing or cannot be parsed yields no mapping, so every target becomes
NO_MATCH. The scoring script credits that as a correct no-match on targets the reference leaves empty. The function
``rescore_no_output`` scores such decisions as incorrect, for the sensitivity analysis. The value-writing categories
are unchanged, because nothing is written.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DECISION_CATS = ["correct_write", "wrong_required", "spurious_write", "missing_required", "withheld_ok"]
CELL_CATS = ["cell_correct", "cell_wrong_required", "cell_missing", "cell_spurious", "cell_empty_ok"]


def _b(s: pd.Series) -> pd.Series:
    return s if s.dtype == bool else s.astype(str).str.lower().eq("true")


def decision_categories(d: pd.DataFrame) -> pd.DataFrame:
    E, C, G = _b(d.emitted), _b(d.correct), _b(d.gold_has_match)
    out = pd.DataFrame(index=d.index)
    out["correct_write"] = E & C & G
    out["wrong_required"] = E & ~C & G
    out["spurious_write"] = E & ~G
    out["missing_required"] = ~E & G
    out["withheld_ok"] = ~E & ~G
    # an emitted value for a target without reference match is never correct (scoring invariant)
    if bool((E & C & ~G).any()):
        raise AssertionError("emitted value scored correct for a target without reference match")
    return out


def cell_categories(d: pd.DataFrame) -> pd.DataFrame:
    """Requires cells_emitted, cells_wrong, cells_expected, cells_missing (from metrics.downstream_cells)."""
    E, G = _b(d.emitted), _b(d.gold_has_match)
    num = lambda c: pd.to_numeric(d[c], errors="coerce").fillna(0)
    ce, cw, cx, cm = num("cells_emitted"), num("cells_wrong"), num("cells_expected"), num("cells_missing")
    rows = d.assign(_x=cx).groupby("pair_id")._x.transform("max")  # instance rows of the pair
    out = pd.DataFrame(index=d.index)
    out["cell_correct"] = np.where(G & E, ce - cw, 0)
    out["cell_wrong_required"] = np.where(G & E, cw, 0)
    out["cell_missing"] = np.where(G & ~E, cm, 0)
    out["cell_spurious"] = np.where(~G & E, cw, 0)
    out["cell_empty_ok"] = np.where(~G & ~E, rows, 0)
    out["cell_expected"] = cx
    out["cell_total"] = rows
    return out


def summary(d: pd.DataFrame) -> dict:
    dc = decision_categories(d)
    n = len(d)
    w = int(dc.wrong_required.sum() + dc.spurious_write.sum())
    written = int(_b(d.emitted).sum())
    req = int(_b(d.gold_has_match).sum())
    r = {f"share_{c}": dc[c].mean() for c in DECISION_CATS}
    r.update(decisions=n, written=written, required=req,
             silent_error_rate=w / n if n else np.nan,
             selective_risk=w / written if written else np.nan,
             value_coverage=written / n if n else np.nan,
             value_completeness=dc.correct_write.sum() / req if req else np.nan,
             accuracy=_b(d.correct).mean())
    if {"cells_emitted", "cells_wrong", "cells_expected", "cells_missing"} <= set(d.columns):
        cc = cell_categories(d)
        tot, exp = cc.cell_total.sum(), cc.cell_expected.sum()
        for c in CELL_CATS:
            r[f"{c}_per_total"] = cc[c].sum() / tot if tot else np.nan
        for c in ["cell_correct", "cell_wrong_required", "cell_missing"]:
            r[f"{c}_per_expected"] = cc[c].sum() / exp if exp else np.nan
        r["cell_spurious_per_expected"] = cc.cell_spurious.sum() / exp if exp else np.nan
    return r


def no_output_rows(d: pd.DataFrame, failures: pd.DataFrame) -> pd.Series:
    """Decisions of LLM-derived methods whose mapping response was missing or unparseable. Uses the
    *_failures.csv that scripts/evaluate.py writes, stage 'map' rows only. A failure at the verification stage alone
    does not count: llm_verify then falls back to the initial mapping."""
    if "stage" not in failures or failures.empty:
        return pd.Series(False, index=d.index)
    f = failures[failures.stage == "map"]
    key = set(zip(f.pair_id, f.model, f["repeat"].fillna(0).astype(int)))
    rep = d.method.str.extract(r"#r(\d)")[0].fillna("0").astype(int)
    hit = [(p, m, r) in key for p, m, r in zip(d.pair_id, d.model, rep)]
    return pd.Series(hit, index=d.index) & d.method.str.startswith("llm")


def rescore_no_output(d: pd.DataFrame, failures: pd.DataFrame) -> pd.Series:
    """Correctness with no-output decisions scored incorrect (a credited no-match becomes incorrect)."""
    return _b(d.correct) & ~no_output_rows(d, failures)


def break_even_ratio(w_a: float, m_a: float, w_b: float, m_b: float) -> float:
    """Cost ratio r = c_w/c_m at which methods A and B have equal expected cost r*w + m (w = wrong-value share,
    m = missing-required share). When A writes fewer wrong values but misses more, A is cheaper for every ratio
    above r. Returns 0.0 if A is never worse (fewer or equal wrong values and no more missing ones). Returns inf if A
    never pays off (more wrong values without fewer missing ones). If A writes more wrong values but misses fewer,
    the roles reverse: the value returned is the ratio *below* which A is cheaper, flagged by the caller."""
    dw, dm = w_b - w_a, m_a - m_b
    if dw >= 0 and dm <= 0:
        return 0.0
    if dw <= 0 and dm >= 0:
        return float("inf")
    return dm / dw
