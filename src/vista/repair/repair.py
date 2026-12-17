"""Module D: bounded, evidence-supported repair.

* conversion_repair: when source and target units are both known and dimensionally
  compatible, replace the numeric part of the transformation by the exact unit
  conversion; add the reduction implied by an explicit target statistic for an
  array-valued source. Never repairs pressure-reference (gauge/absolute) offsets,
  because the required atmospheric reference is not evidenced.
* alternative_candidates: deterministic, bounded candidate list for a target
  (the proposer's own alternatives first, then top-k lexical candidates).
No LLM is called during repair.
"""
from __future__ import annotations

from typing import Optional

from rapidfuzz import fuzz

from ..metadata import Profile
from ..schema import Attribute, Mapping, Schema, Transform
from ..units import linear_coefficients

_STAT_TO_REDUCE = {"mean": "mean", "max": "max", "min": "min", "median": "median", "rms": "rms"}


def conversion_repair(sp: Profile, tp: Profile, tr: Transform) -> Optional[Transform]:
    if tp.role != "quantity" or sp.unit is None or tp.unit is None:
        return None
    if sp.unit.dimensionality != tp.unit.dimensionality:
        return None
    ops = []
    if sp.cardinality == "array" and tp.cardinality == "scalar":
        fn = _STAT_TO_REDUCE.get(tp.aggregation or "")
        if fn is None:
            return None
        ops.append({"op": "reduce", "fn": fn})
    scale, offset = linear_coefficients(sp.unit, tp.unit)
    if abs(scale - 1.0) < 1e-12 and abs(offset) < 1e-12:
        ops.append({"op": "identity"})
    else:
        ops.append({"op": "convert", "from": sp.unit.pint_expr, "to": tp.unit.pint_expr})
    return Transform(ops)


def _attr_text(a: Attribute) -> str:
    parts = [a.name, a.description or "", a.type or "", a.unit or ""]
    return " ".join(p for p in parts if p).lower().replace("_", " ")


def lexical_scores(source: Schema, target_attr: Attribute) -> list[tuple[str, float]]:
    tt = _attr_text(target_attr)
    sc = [(a.name, fuzz.token_set_ratio(_attr_text(a), tt) / 100.0) for a in source.attributes]
    return sorted(sc, key=lambda x: -x[1])


def alternative_candidates(source: Schema, target_attr: Optional[Attribute], m: Mapping, k: int) -> list[str]:
    if target_attr is None:
        return []
    out = [a for a in (m.alternatives or []) if a]
    for name, _ in lexical_scores(source, target_attr)[:k]:
        if name not in out:
            out.append(name)
    return out[: max(k, len(m.alternatives or []))]
