"""Module F + metrics: reference transforms, decision scoring and downstream execution.

Scoring unit = one target attribute of one schema pair ("mapping decision").
A system output for a decision is (outcome, final_source, final_transform):
  committed   : outcome != ABSTAIN
  emitted     : committed and final_source is not None (a value is written to the target)
  correct     : the decision equals the reference (right source + value-equivalent transform,
                or 'no match' when the reference has no source)
  silent error: emitted but not correct (an integrated value would be wrong or spurious)
Transform equivalence is decided by *executing* both transforms on held-out instance values
(Dataset B/C) or probe values (Dataset A), never by comparing formulas syntactically.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..schema import Transform
from ..transform import apply_transform
from ..units import MTCONNECT_UNITS

ABSTAIN = "ABSTAIN"


def gold_transform(g: dict) -> Transform:
    ops = []
    if g.get("reduce"):
        ops.append({"op": "reduce", "fn": g["reduce"]})
    if g.get("ops"):
        ops += g["ops"]
    elif g.get("src_unit") and g.get("target_unit"):
        tu = MTCONNECT_UNITS.get(g["target_unit"], g["target_unit"])
        ops.append({"op": "convert", "from": g["src_unit"], "to": tu})
    return Transform(ops or [{"op": "identity"}])


def reference_variants(g: dict) -> list[dict]:
    """The primary reference plus any alternative references that are also defensible. Each alternative is a
    partial dict that overrides fields of the primary, e.g. {"src_unit": "bar"}. Adjudication files written by
    scripts/import_human_review.py use this; the frozen reference files contain no alternatives, so for them
    scoring is unchanged."""
    out = [g]
    for alt in g.get("alternatives") or []:
        v = dict(g); v.update(alt); v.pop("alternatives", None)
        out.append(v)
    return out


def _close(a, b) -> bool:
    try:
        fa, fb = float(a), float(b)
        return bool(np.isclose(fa, fb, rtol=2e-3, atol=1e-6 * (1 + abs(fb))))
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def _safe_apply(tr: Transform, v):
    try:
        return apply_transform(tr, v), None
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:120]


def transform_equivalent(pred: Transform, gold: Transform, values: list) -> bool:
    if not values:
        return False
    for v in values:
        if v is None:
            continue
        g, ge = _safe_apply(gold, v)
        p, pe = _safe_apply(pred, v)
        if ge is not None:
            continue
        if pe is not None or not _close(p, g):
            return False
    return True


def score_decision(outcome: str, src: Optional[str], tr: Optional[dict], g: dict, instances: Optional[list],
                   probe_for_a: bool = False) -> dict:
    gold_src = g["sources"]
    committed = outcome != ABSTAIN
    emitted = committed and src is not None
    res = {"committed": committed, "emitted": emitted, "gold_has_match": bool(gold_src)}
    if g.get("status") == "indeterminate":  # adjudicated as indeterminate: scored, but excluded by the analyses
        res["indeterminate"] = True
    if not committed:
        res.update(corr_ok=False, correct=False, silent_error=False, transform_ok=None)
        return res
    if src is None:
        ok = not gold_src
        res.update(corr_ok=ok, correct=ok, silent_error=False, transform_ok=None)
        return res
    variants = reference_variants(g)
    corr_ok = any(src in (v.get("sources") or []) for v in variants)
    t_ok = False
    for v in variants:
        if t_ok or src not in (v.get("sources") or []):
            continue
        ptr = Transform.from_any(tr)
        gtr = gold_transform(v)
        if probe_for_a or not instances:
            vals = [1.0, 10.0, 123.0]
            vals = [x for x in (instances or [])] or vals
            t_ok = transform_equivalent(ptr, gtr, [r.get(src) if isinstance(r, dict) else r for r in vals])
        else:
            t_ok = transform_equivalent(ptr, gtr, [r.get(src) for r in instances])
    res.update(corr_ok=corr_ok, correct=bool(corr_ok and t_ok), silent_error=not bool(corr_ok and t_ok), transform_ok=t_ok)
    return res


def downstream_cells(outcome: str, src: Optional[str], tr: Optional[dict], g: dict, instances: list) -> dict:
    """Execute the emitted mapping on every instance row and compare with the reference value."""
    out = {"cells_emitted": 0, "cells_wrong": 0, "cells_expected": 0, "cells_missing": 0}
    if not instances:
        return out
    gold_src = g["sources"]
    gtr = gold_transform(g)
    n = len(instances)
    if gold_src:
        out["cells_expected"] = n
    emitted = outcome != ABSTAIN and src is not None
    if not emitted:
        if gold_src:
            out["cells_missing"] = n
        return out
    ptr = Transform.from_any(tr)
    variants = [v for v in reference_variants(g) if src in (v.get("sources") or [])]
    vtrs = [gold_transform(v) for v in variants]
    for r in instances:
        out["cells_emitted"] += 1
        pv, pe = _safe_apply(ptr, r.get(src))
        if not gold_src or not variants:
            out["cells_wrong"] += 1
            continue
        ok = False
        for vtr in vtrs:  # a cell is correct if it equals the value under any defensible reference
            gv, ge = _safe_apply(vtr, r.get(src))
            if pe is None and (ge is not None or _close(pv, gv)):
                ok = True; break
        if not ok:
            out["cells_wrong"] += 1
    return out
