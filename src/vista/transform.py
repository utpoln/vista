"""Safe interpreter for the restricted transformation DSL (no eval/exec)."""
from __future__ import annotations

from typing import Any, Optional

import numpy as np

from .schema import Transform
from .units import parse_unit, convert_values

REDUCERS = {"mean": np.mean, "average": np.mean, "avg": np.mean, "max": np.max, "maximum": np.max,
            "min": np.min, "minimum": np.min, "sum": np.sum, "last": lambda a: a[-1], "first": lambda a: a[0],
            "median": np.median, "rms": lambda a: float(np.sqrt(np.mean(np.square(a))))}
ALLOWED_OPS = {"identity", "reduce", "linear", "convert", "cast"}


class TransformError(ValueError):
    pass


def validate_transform(t: Transform) -> Optional[str]:
    """Return an error message if the transform is not well-formed, else None."""
    for o in t.ops:
        op = o.get("op")
        if op not in ALLOWED_OPS:
            return f"unsupported op {op!r}"
        if op == "reduce" and str(o.get("fn", "")).lower() not in REDUCERS:
            return f"unsupported reducer {o.get('fn')!r}"
        if op == "linear":
            try:
                float(o.get("scale", 1.0)); float(o.get("offset", 0.0))
            except (TypeError, ValueError):
                return "non-numeric linear coefficients"
        if op == "convert":
            if parse_unit(o.get("from"), "") is None and parse_unit(o.get("from"), "temperature") is None:
                return f"unparseable unit {o.get('from')!r}"
            if parse_unit(o.get("to"), "") is None and parse_unit(o.get("to"), "temperature") is None:
                return f"unparseable unit {o.get('to')!r}"
    return None


def _conv_unit(u: str):
    return parse_unit(u, "") or parse_unit(u, "temperature")


def apply_transform(t: Transform, value: Any) -> Any:
    """Apply transform to one record value (scalar or list for array-valued fields)."""
    x = value
    for o in t.ops:
        op = o.get("op")
        if op == "identity":
            continue
        if op == "reduce":
            if not isinstance(x, (list, tuple, np.ndarray)):
                raise TransformError("reduce applied to scalar")
            x = float(REDUCERS[str(o["fn"]).lower()](np.asarray(x, dtype=float)))
        elif op == "linear":
            x = _num(x) * float(o.get("scale", 1.0)) + float(o.get("offset", 0.0))
        elif op == "convert":
            s, d = _conv_unit(o.get("from")), _conv_unit(o.get("to"))
            if s is None or d is None:
                raise TransformError("unparseable unit in convert")
            r = convert_values(_num(x), s, d)
            x = float(r) if np.ndim(r) == 0 else r
        elif op == "cast":
            to = o.get("to")
            if to == "string":
                x = str(x)
            elif to == "integer":
                x = int(round(_num(x)))
            elif to == "float":
                x = float(_num(x))
            else:
                raise TransformError(f"bad cast {to}")
        else:
            raise TransformError(f"unsupported op {op}")
    return x


def _num(x):
    if isinstance(x, (list, tuple, np.ndarray)):
        return np.asarray(x, dtype=float)
    if isinstance(x, str):
        return float(x)
    return float(x)


def has_reduce(t: Transform) -> Optional[str]:
    for o in t.ops:
        if o.get("op") == "reduce":
            return str(o.get("fn")).lower()
    return None


def numeric_part(t: Transform) -> Transform:
    """Transform without reduce/cast ops, to compare the numeric scalar mapping."""
    return Transform([o for o in t.ops if o.get("op") in ("identity", "linear", "convert")] or [{"op": "identity"}])
