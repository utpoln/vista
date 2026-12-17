"""Module C: typed semantic constraints with three-valued outcomes.

Each constraint returns (status, reason) with status in
  SAT  - compatibility established from explicit evidence
  VIOL - incompatibility proven from explicit evidence
  UNK  - evidence insufficient on at least one side
  NA   - constraint not applicable to this target/source pair
Passing all applicable constraints establishes *compatibility with respect to the
modelled semantic dimensions*, not full semantic equivalence.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..metadata import Profile
from ..schema import Attribute, Transform
from ..transform import apply_transform, numeric_part, has_reduce, validate_transform, TransformError
from ..units import convert_values

SAT, VIOL, UNK, NA = "SAT", "VIOL", "UNK", "NA"
ALL_CONSTRAINTS = ["C1_type", "C2_dimension", "C3_conversion", "C4_pressure_ref", "C5_aggregation",
                   "C6_identifier", "C7_temporal", "C8_cardinality", "C9_domain", "C10_setpoint"]
_PHYS_KINDS = {"temperature", "pressure", "torque"}


def c1_type(sp: Profile, tp: Profile, tr: Transform):
    s, t = sp.dtype, tp.dtype
    if s is None or t is None:
        return UNK, "datatype unknown"
    if s == t:
        return SAT, f"{s}->{t}"
    if t == "string" and s in ("numeric", "boolean"):
        return SAT, "numeric/boolean rendered as string"
    if t == "numeric" and s == "boolean":
        return VIOL, "boolean signal to numeric quantity"
    if t == "state" or tp.role == "state":
        return SAT if s in ("boolean", "string", "numeric") else VIOL, "state"
    return VIOL, f"incompatible datatypes {s}->{t}"


def c2_dimension(sp: Profile, tp: Profile, tr: Transform):
    if tp.role != "quantity":
        if sp.role == "quantity" and sp.unit is not None and tp.role in ("identifier", "timestamp"):
            return VIOL, f"physical quantity ({sp.unit_raw}) mapped to {tp.role}"
        return NA, "target is not a physical quantity"
    if sp.role in ("identifier", "timestamp"):
        return VIOL, f"source is a {sp.role}, target is a quantity"
    if tp.unit is None:
        return UNK, "target unit unknown"
    if sp.unit is not None:
        if sp.unit.dimensionality == tp.unit.dimensionality:
            return SAT, f"{sp.unit.pint_expr} ~ {tp.unit.pint_expr}"
        return VIOL, f"dimension mismatch {sp.unit.dimensionality} vs {tp.unit.dimensionality}"
    sk, tk = sp.kinds & _PHYS_KINDS, tp.kinds & _PHYS_KINDS
    if sk and tk and not (sk & tk):
        return VIOL, f"quantity kind mismatch {sk} vs {tk}"
    if sp.unit_raw:
        return UNK, f"source unit {sp.unit_raw!r} could not be resolved"
    return UNK, "source unit not documented"


def _probe_values(src_attr: Attribute, sp: Profile) -> list[float]:
    vals = []
    for v in src_attr.sample_values or []:
        if isinstance(v, (list, tuple)):
            vals.extend(float(x) for x in v[:3] if _isnum(x))
        elif _isnum(v):
            vals.append(float(v))
    return vals[:8] + [1.0, 10.0, 100.0]


def _isnum(x) -> bool:
    try:
        float(x); return not isinstance(x, bool)
    except (TypeError, ValueError):
        return False


def c3_conversion(sp: Profile, tp: Profile, tr: Transform, src_attr: Attribute):
    err = validate_transform(tr)
    if err:
        return VIOL, f"malformed transform: {err}"
    if tp.role != "quantity":
        num_ops = [o for o in tr.ops if o.get("op") in ("linear", "convert")]
        return (VIOL, "numeric transformation applied to non-quantity") if num_ops else (NA, "no numeric conversion needed")
    if sp.unit is None or tp.unit is None:
        return UNK, "conversion unverifiable without both units"
    if sp.unit.dimensionality != tp.unit.dimensionality:
        return NA, "dimension already violated"
    xs = np.asarray(_probe_values(src_attr, sp))
    try:
        expected = np.asarray(convert_values(xs, sp.unit, tp.unit), dtype=float)
        got = np.asarray([apply_transform(numeric_part(tr), float(x)) for x in xs], dtype=float)
    except (TransformError, Exception) as e:  # noqa: BLE001 - any failure is a violation of the contract
        return VIOL, f"transform not executable: {e}"
    if np.allclose(got, expected, rtol=2e-3, atol=1e-6 * (1 + np.abs(expected).max())):
        return SAT, "transformation agrees with unit conversion on probe values"
    return VIOL, f"transformation disagrees with {sp.unit.pint_expr}->{tp.unit.pint_expr} conversion"


def c4_pressure_ref(sp: Profile, tp: Profile, tr: Transform):
    if tp.pressure_ref is None:
        return NA, "target has no pressure reference"
    s = sp.pressure_ref
    if s is None:
        return UNK, "source pressure reference (absolute/gauge) undocumented"
    if s == tp.pressure_ref:
        return SAT, f"{s}"
    if tp.pressure_ref == "gauge" and s == "non_absolute":
        return SAT, "negative values exclude absolute pressure; consistent with gauge"
    return VIOL, f"pressure reference mismatch: source {s} vs target {tp.pressure_ref}"


def c5_aggregation(sp: Profile, tp: Profile, tr: Transform):
    if tp.aggregation is None:
        return NA, "target aggregation not defined"
    red = has_reduce(tr)
    if sp.cardinality == "array" and red:
        eff = {"average": "mean", "avg": "mean", "maximum": "max", "minimum": "min"}.get(red, red)
        if tp.aggregation == "instantaneous":
            return VIOL, f"array reduced by {red} but target is an instantaneous value"
        return (SAT, f"reduce {red} matches {tp.aggregation}") if eff == tp.aggregation else \
            (VIOL, f"reduce {red} vs target statistic {tp.aggregation}")
    s = sp.aggregation
    if s is None:
        return UNK, "source aggregation undocumented"
    if s == tp.aggregation:
        return SAT, s
    return VIOL, f"aggregation mismatch: source {s} vs target {tp.aggregation}"


def c6_identifier(sp: Profile, tp: Profile, tr: Transform):
    if tp.role != "identifier":
        if sp.role == "identifier" and tp.role in ("quantity", "count"):
            return VIOL, "identifier mapped to a measured quantity"
        return NA, "target not an identifier"
    if sp.role in ("quantity", "timestamp", "state"):
        return VIOL, f"source role {sp.role} is not an identifier"
    if sp.role != "identifier":
        return UNK, "source not documented as an identifier"
    if tp.id_entity not in (None, "any") and sp.id_entity is not None and sp.id_entity != tp.id_entity:
        return VIOL, f"identifies {sp.id_entity}, target identifies {tp.id_entity}"
    if tp.id_scope in ("unique", "global"):
        if sp.id_scope == "local":
            return VIOL, f"local identifier cannot populate {tp.id_scope} identifier"
        if tp.id_scope == "global" and sp.id_scope == "unique":
            return UNK, "unique serial but global uniqueness undocumented"
        if sp.id_scope is None:
            return UNK, "identifier scope undocumented"
    if tp.id_entity not in (None, "any") and sp.id_entity is None:
        return UNK, "identified entity undocumented"
    return SAT, f"entity={sp.id_entity} scope={sp.id_scope}"


def c7_temporal(sp: Profile, tp: Profile, tr: Transform):
    if tp.role != "timestamp":
        if sp.role == "timestamp" and tp.role in ("quantity", "identifier"):
            return VIOL, f"temporal attribute ({sp.temporal}) mapped to {tp.role}"
        return NA, "target not temporal"
    if sp.temporal is None:
        return UNK, "temporal role of source undocumented"
    if sp.temporal == tp.temporal:
        return SAT, sp.temporal
    return VIOL, f"temporal role mismatch: {sp.temporal} vs {tp.temporal}"


def c8_cardinality(sp: Profile, tp: Profile, tr: Transform):
    if tp.cardinality is None or sp.cardinality is None:
        return UNK, "cardinality unknown"
    red = has_reduce(tr)
    if sp.cardinality == "array" and tp.cardinality == "scalar":
        return (SAT, f"array reduced by {red}") if red else (VIOL, "array-valued source to scalar target without reduction")
    if sp.cardinality == "scalar" and red:
        return VIOL, "reduction applied to scalar source"
    return SAT, f"{sp.cardinality}->{tp.cardinality}"


def c9_domain(sp: Profile, tp: Profile, tr: Transform, src_attr: Attribute):
    if tp.domain is None or tp.role != "quantity":
        return NA, "no target domain restriction"
    xs = []
    for v in src_attr.sample_values or []:
        xs.append(v)
    if not xs:
        return UNK, "no instance values to check domain"
    try:
        ys = [apply_transform(tr, v) for v in xs]
        ys = np.asarray([float(y) for y in ys])
    except Exception as e:  # noqa: BLE001
        return UNK, f"domain not checkable: {e}"
    lo, hi = tp.domain
    if (lo is not None and np.any(ys < lo - 1e-9)) or (hi is not None and np.any(ys > hi + 1e-9)):
        return VIOL, f"transformed values outside admissible range {tp.domain}"
    return SAT, "transformed instance values within admissible range"


def c10_setpoint(sp: Profile, tp: Profile, tr: Transform):
    if tp.setpoint is None:
        return NA, "target does not distinguish actual/commanded values"
    if sp.setpoint is None:
        return UNK, "source actual/commanded semantics undocumented"
    if sp.setpoint == tp.setpoint:
        return SAT, sp.setpoint
    return VIOL, f"{sp.setpoint} value mapped to {tp.setpoint} target"


def evaluate_all(sp: Profile, tp: Profile, tr: Transform, src_attr: Attribute,
                 enabled: Optional[list[str]] = None) -> dict:
    enabled = enabled or ALL_CONSTRAINTS
    out = {}
    fns = {"C1_type": lambda: c1_type(sp, tp, tr), "C2_dimension": lambda: c2_dimension(sp, tp, tr),
           "C3_conversion": lambda: c3_conversion(sp, tp, tr, src_attr),
           "C4_pressure_ref": lambda: c4_pressure_ref(sp, tp, tr), "C5_aggregation": lambda: c5_aggregation(sp, tp, tr),
           "C6_identifier": lambda: c6_identifier(sp, tp, tr), "C7_temporal": lambda: c7_temporal(sp, tp, tr),
           "C8_cardinality": lambda: c8_cardinality(sp, tp, tr), "C9_domain": lambda: c9_domain(sp, tp, tr, src_attr),
           "C10_setpoint": lambda: c10_setpoint(sp, tp, tr)}
    for c in ALL_CONSTRAINTS:
        out[c] = fns[c]() if c in enabled else (NA, "disabled")
    return out


def obligations(tp: Profile) -> list[str]:
    """Evidence obligations: constraints that must be SAT (not merely non-violated) before
    a mapping into this target may be accepted."""
    ob = ["C1_type"]
    if tp.role == "quantity":
        ob += ["C2_dimension", "C3_conversion"]
        if tp.pressure_ref:
            ob.append("C4_pressure_ref")
        if tp.aggregation not in (None, "instantaneous"):
            ob.append("C5_aggregation")
    elif tp.role == "identifier":
        ob.append("C6_identifier")
    elif tp.role == "timestamp":
        ob.append("C7_temporal")
    return ob
